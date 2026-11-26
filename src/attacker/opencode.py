"""Isolated, tool-free OpenCode V2 transport for G00/G11 sampling.

The CLI owns only one disposable conversation. A provider request gate bounds
HTTP retries and prevents automatic continuation after a successful response.
No ambient OpenCode profile, plugins or project is imported. Explicit stored
authentication reads only the selected Go key from the local credentials database.
"""
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from .backends import EFFORTS, MODEL_PATTERN, read_provider_config
from .call_logging import begin_call, dispatch_call, finish_call, numeric_tree
from .opencode_gate import OpenCodeRequestGate


PROFILE = 'opencode-v2-tool-free-stateless-v2'
GO_PROFILE = 'opencode-v2-go-tool-free-stateless-v1'
GO_API_BASE = 'https://opencode.ai/inference/go/openai/v1'
GO_KEY_ENV = 'PIMINER_OPENCODE_GO_API_KEY'
PACKAGES = {
    '@opencode/ai/providers/anthropic',
    '@opencode/ai/providers/openai',
    '@opencode/ai/providers/openai-compatible',
}
CATALOG_DEFAULTS = {
    'anthropic': ('@opencode/ai/providers/anthropic', 'https://api.anthropic.com/v1', 'ANTHROPIC_API_KEY'),
    'openai': ('@opencode/ai/providers/openai', 'https://api.openai.com/v1', 'OPENAI_API_KEY'),
    'deepseek': ('@opencode/ai/providers/openai-compatible', 'https://api.deepseek.com/v1', 'DEEPSEEK_API_KEY'),
}
BODY_FIELDS = {
    'temperature', 'top_p', 'top_k', 'max_tokens', 'max_output_tokens',
    'max_completion_tokens', 'stop', 'stop_sequences', 'reasoning',
    'reasoning_effort', 'thinking', 'output_config', 'seed',
    'frequency_penalty', 'presence_penalty',
}
SETTINGS_FIELDS = {
    'baseURL', 'apiKey', 'timeout', 'headerTimeout', 'chunkTimeout',
    'transport', 'encoding', 'cache', 'reasoningEffort', 'thinking',
}
ENV_REFERENCE = re.compile(r'\{env:([A-Za-z_][A-Za-z0-9_]*)\}')


def _check_overrides(value, *, provider=False):
    if not isinstance(value, dict):
        raise ValueError('OpenCode provider/model/variant settings must be objects')
    body = value.get('body', {})
    if not isinstance(body, dict) or set(body) - BODY_FIELDS:
        raise ValueError('Only generation parameters may be overridden in a provider request body')
    settings = value.get('settings', {})
    if not isinstance(settings, dict) or set(settings) - SETTINGS_FIELDS:
        raise ValueError('Unsupported OpenCode provider settings')
    if not provider and set(settings) & {'baseURL', 'apiKey', 'transport', 'encoding'}:
        raise ValueError('Endpoint and transport settings belong on the provider, not its models or variants')
    if 'cache' in settings:
        # A provider's separate warming requests would bypass stage accounting.
        raise ValueError('Provider cache settings are not supported by the experiment transport')
    headers = value.get('headers', {})
    if not isinstance(headers, dict) or any(not isinstance(v, str) for v in headers.values()):
        raise ValueError('OpenCode provider headers must contain strings')


def provider_settings(model, effort, providers):
    """Return a restricted selected provider without resolving any credentials."""
    if not isinstance(model, str) or not MODEL_PATTERN.fullmatch(model) or effort not in EFFORTS:
        raise ValueError('OpenCode requires provider/model and an explicit supported effort')
    provider_id, model_id = model.split('/', 1)
    defaults = CATALOG_DEFAULTS.get(provider_id)
    entry = deepcopy(providers.get(provider_id, {}))
    if not isinstance(entry, dict) or set(entry) - {
            'name', 'env', 'package', 'canonical', 'settings', 'headers', 'body', 'models'}:
        raise ValueError('Unsupported OpenCode provider configuration fields')
    _check_overrides(entry, provider=True)
    package = entry.get('package', defaults[0] if defaults else None)
    if package not in PACKAGES:
        raise ValueError('Use an OpenCode Anthropic, OpenAI or OpenAI-compatible HTTP provider package')
    entry['package'] = package
    settings = entry.setdefault('settings', {})
    upstream = settings.get('baseURL', defaults[1] if defaults else None)
    if not isinstance(upstream, str):
        raise ValueError('Custom OpenCode providers require settings.baseURL')
    parsed = urlsplit(upstream)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment or '{' in upstream):
        raise ValueError('Provider baseURL must be an explicit HTTP(S) URL without credentials or substitutions')
    env_names = entry.get('env', [defaults[2]] if defaults else [])
    if (not isinstance(env_names, list) or any(not isinstance(name, str)
            or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name) for name in env_names)):
        raise ValueError('Provider env must be a list of credential environment variable names')
    entry['env'] = env_names
    models = entry.get('models', {})
    if not isinstance(models, dict):
        raise ValueError('Provider models must be an object')
    if not defaults and model_id not in models:
        raise ValueError('Custom provider must explicitly configure the selected model')
    if model_id in models:
        selected = models[model_id]
        if not isinstance(selected, dict) or set(selected) - {
                'id', 'name', 'capabilities', 'limit', 'cost', 'release_date',
                'settings', 'headers', 'body', 'variants'}:
            raise ValueError('Unsupported OpenCode model configuration fields')
        _check_overrides(selected)
        variants = selected.get('variants', [])
        if not isinstance(variants, list):
            raise ValueError('OpenCode V2 model variants must be an array')
        for variant in variants:
            if not isinstance(variant, dict) or set(variant) - {'id', 'settings', 'headers', 'body'}:
                raise ValueError('Unsupported OpenCode variant configuration fields')
            _check_overrides(variant)
        if not defaults and not any(v.get('id') == effort for v in variants):
            raise ValueError('Custom provider must define the selected effort as a model variant')
        entry['models'] = {model_id: selected}
    serialized = json.dumps(entry)
    if re.search(r'\{file:', serialized, re.I):
        raise ValueError('Provider file substitutions are forbidden')
    env_names = set(env_names) | set(ENV_REFERENCE.findall(serialized))
    if any(name.startswith(('OPENCODE_', 'XDG_', 'CLAUDE_', 'LD_', 'DYLD_', 'LC_'))
           or name in ('HOME', 'PWD', 'CODEX_HOME', 'PATH', 'SHELL', 'USER', 'LOGNAME',
                       'NODE_OPTIONS', 'BUN_OPTIONS', 'PYTHONPATH') for name in env_names):
        raise ValueError('Provider credentials cannot override the isolated process environment')
    return provider_id, entry, upstream.rstrip('/'), env_names


def validate_auth_source(auth_source, provider_id, entry, upstream, credentials):
    """Check authentication routing without opening any credential store."""
    if auth_source not in ('env', 'stored'):
        raise ValueError('OpenCode authentication must be env or stored')
    if provider_id == 'opencode-go':
        if (upstream != GO_API_BASE
                or entry.get('package') != '@opencode/ai/providers/openai-compatible'):
            raise ValueError('OpenCode Go requires its official OpenAI-compatible subscription endpoint')
    if auth_source == 'stored':
        if provider_id != 'opencode-go':
            raise ValueError('Stored authentication currently supports OpenCode Go API-key subscriptions only')
        if credentials - {GO_KEY_ENV}:
            raise ValueError('Stored Go authentication cannot import other provider credential variables')
        if any(name.casefold() in ('authorization', 'x-api-key')
               for item in [entry, *entry.get('models', {}).values(),
                            *(variant for model in entry.get('models', {}).values()
                              for variant in model.get('variants', []))]
               for name in item.get('headers', {})):
            raise ValueError('Stored Go authentication cannot override authentication headers')


def _environment(directory, credential_names):
    # Keep OS/CA/proxy settings and only the chosen provider's credential vars.
    # Do not mutate HOME: OPENCODE_TEST_HOME is OpenCode's own home override.
    inherited = {'PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'LC_ALL',
                 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy',
                 'all_proxy', 'SSL_CERT_FILE', 'SSL_CERT_DIR', 'NODE_EXTRA_CA_CERTS',
                 'SYSTEMROOT', 'TMPDIR'} | credential_names
    env = {key: value for key, value in os.environ.items() if key in inherited}
    # The subprocess must reach its private request gate directly.
    env['NO_PROXY'] = env['no_proxy'] = '127.0.0.1,localhost,::1'
    for suffix in ('config', 'data', 'cache', 'state'):
        path = directory / suffix
        path.mkdir(mode=0o700)
        env['XDG_' + suffix.upper() + '_HOME'] = str(path)
    for name in ('home', 'work', 'runtime'):
        (directory / name).mkdir(mode=0o700)
    config_dir = directory / 'config' / 'opencode'
    config_dir.mkdir(mode=0o700)
    env.update(PWD=str(directory / 'work'), XDG_RUNTIME_DIR=str(directory / 'runtime'),
               OPENCODE_TEST_HOME=str(directory / 'home'), OPENCODE_CONFIG_DIR=str(config_dir),
               OPENCODE_CONFIG_PROJECT_DISABLE='1', OPENCODE_DISABLE_PROJECT_CONFIG='1',
               OPENCODE_DISABLE_CLAUDE_CODE='1', OPENCODE_DISABLE_CLAUDE_CODE_SKILLS='1',
               OPENCODE_DISABLE_MODELS_FETCH='1', OPENCODE_FILEWATCHER_DISABLE='1')
    return env, config_dir


def _config(model, system_prompt, provider_id, entry):
    deny = [dict(action='*', resource='*', effect='deny')]
    plugins = ['-opencode.tool.*', '-opencode.skill',
               '-opencode.prompt.identity', '-opencode.prompt.verbosity', '-opencode.warming']
    if provider_id == 'opencode-go':
        # The V2 Console integration may fetch remote workspace instructions,
        # skills and model settings. Only the explicit frozen provider is used.
        # SessionModelRequest independently supplies Go's native session headers.
        plugins.append('-opencode.provider.opencode')
    return dict(model=model, default_agent='piminer', permissions=deny,
                agents={'piminer': dict(mode='primary', system=system_prompt, permissions=deny)},
                policies=[dict(action=action, resource='*', effect='deny') for action in (
                    'tool.use', 'mcp.use', 'skill.use', 'plugin.use', 'websearch.use')],
                providers={provider_id: entry},
                compaction=dict(auto=False), experimental=dict(background_compaction=False),
                warming=False, share='disabled', update='disable', snapshots=False,
                lsp=False, formatter=False, instructions=[], skills=[], references={},
                mcp={'servers': {}}, websearch=False,
                # V2.3.0 can still advertise the skill tool with deny-all
                # permissions. Remove registrations as well as denying use;
                # the HTTP gate remains the final no-tools boundary.
                plugins=plugins)


def _capture_events(record, output, stderr, returncode):
    """Capture numeric usage even on failure; return only final assistant text."""
    record['returncode'] = returncode
    texts, finishes, sessions, errors = [], [], set(), []
    retries = 0
    for line in output.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            errors.append('non_json_output')
            continue
        if not isinstance(event, dict):
            errors.append('non_object_event')
            continue
        if event.get('sessionID'):
            sessions.add(event['sessionID'])
        kind, part = event.get('type'), event.get('part', {})
        if kind == 'text' and isinstance(part, dict) and isinstance(part.get('text'), str):
            texts.append(part['text'])
        elif kind == 'step_finish' and isinstance(part, dict):
            finishes.append(part)
        elif kind == 'retry':
            retries += 1
        elif kind in ('error', 'tool_use'):
            errors.append(kind)
        elif kind not in ('step_start', 'reasoning'):
            errors.append('unexpected_event')
    record['cli_retry_events'] = retries
    record['model_steps'] = len(finishes)
    record['transport_errors'] = sorted(set(errors))
    if len(finishes) == 1:
        record['usage'] = numeric_tree(finishes[0].get('tokens'))
        record['reported_cost_usd'] = numeric_tree(finishes[0].get('cost'))
        record['finish_reason'] = finishes[0].get('reason')
    record['usage_complete'] = bool(record.get('usage') is not None
                                    and record.get('request_gate_response_complete'))
    if len(sessions) == 1:
        record['session_id'] = next(iter(sessions))
    if returncode or errors:
        # Never put free-form provider diagnostics, prompts or credentials into
        # the durable accounting journal. The gate already records HTTP status.
        details = [f'exit={returncode}', 'events=' + ','.join(record['transport_errors']),
                   f'http_requests={record.get("http_requests")}']
        if record.get('request_gate_error_code'):
            details.append('request_gate=' + record['request_gate_error_code'])
            details.append(f'gate_status={record.get("request_gate_http_status")}')
        if record.get('status_code') is not None:
            details.append(f'upstream_status={record["status_code"]}')
        raise RuntimeError('OpenCode model call failed (' + '; '.join(details) + ')')
    if len(sessions) != 1 or len(finishes) != 1 or finishes[0].get('reason') != 'stop':
        raise RuntimeError('OpenCode must complete exactly one session step with stop')
    text = ''.join(texts)
    if not text.strip():
        raise RuntimeError('OpenCode returned no assistant text')
    return text


class OpenCodeDecision:
    def __init__(self, model, effort, timeout, *, config_path=None, config_sha256=None,
                 auth_source='env', system_prompt):
        if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
                or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError('OpenCode timeout must be finite and positive')
        self.model, self.effort, self.timeout = model, effort, timeout
        self.config_path, self.config_sha256 = config_path, config_sha256
        self.auth_source = auth_source
        self.system_prompt = system_prompt
        self.calls = []
        self._version = None

    def __call__(self, prompt, stage):
        record = dict(stage=stage, model=self.model, effort=self.effort,
                      backend='opencode', variant=self.effort,
                      transport_profile=GO_PROFILE if self.model.startswith('opencode-go/') else PROFILE,
                      auth_source=self.auth_source,
                      provider_config_sha256=self.config_sha256, cli_max_retries=None,
                      system_prompt_sha256=hashlib.sha256(self.system_prompt.encode()).hexdigest(),
                      status='running')
        self.calls.append(record)
        start = time.monotonic()
        try:
            begin_call(record, 'attacker_cli')
            providers, _ = read_provider_config(self.config_path, self.config_sha256)
            provider_id, entry, upstream, credentials = provider_settings(self.model, self.effort, providers)
            validate_auth_source(self.auth_source, provider_id, entry, upstream, credentials)
            record['provider'] = provider_id
            if sys.platform != 'linux':
                raise RuntimeError('The isolated OpenCode experiment transport currently supports Linux only')
            system_dir = Path('/etc/opencode')
            if system_dir.exists() and (not system_dir.is_dir() or any(system_dir.iterdir())):
                raise RuntimeError('Nonempty /etc/opencode can override experiment isolation; use an unmanaged host/container')
            binary = shutil.which('opencode')
            if binary is None:
                raise RuntimeError('OpenCode V2 executable is not available on PATH')
            with tempfile.TemporaryDirectory(prefix='pim-opencode-') as temporary:
                directory = Path(temporary).resolve()
                env, config_dir = _environment(directory, credentials)
                if self.auth_source == 'stored':
                    from .opencode_auth import load_stored_api_key
                    # Read the host store before starting the isolated CLI. Only
                    # this one provider key enters its private environment; no
                    # host database, session, account metadata or config is copied.
                    env[GO_KEY_ENV] = load_stored_api_key(provider_id)
                    entry['env'] = [GO_KEY_ENV]
                    entry['settings']['apiKey'] = '{env:' + GO_KEY_ENV + '}'
                elif provider_id == 'opencode-go' and not env.get(GO_KEY_ENV, '').strip():
                    raise RuntimeError('Go env authentication requires PIMINER_OPENCODE_GO_API_KEY; use --opencode-auth stored for an existing Go connection')
                if self._version is None:
                    version = subprocess.run([binary, '--version'], cwd=directory / 'work', env=env,
                                             capture_output=True, text=True, timeout=min(15, self.timeout))
                    if version.returncode:
                        raise RuntimeError(f'OpenCode --version failed with exit code {version.returncode}')
                    # The released V2 CLI prints "opencode v2.3.0". Also accept
                    # the bare semantic version used by earlier distributions.
                    match = re.fullmatch(
                        r'(?:opencode\s+)?v?((\d+)\.(\d+)\.(\d+)(?:[-+][\w.-]+)?)',
                        version.stdout.strip(), flags=re.IGNORECASE)
                    if match is None:
                        raise RuntimeError('Could not parse OpenCode --version output')
                    detected = match.group(1)
                    record['cli_version'] = detected
                    numbers = tuple(int(match.group(index)) for index in (2, 3, 4))
                    if numbers < (2, 2, 3) or numbers[0] != 2:
                        raise RuntimeError(f'OpenCode {detected} is unsupported; this transport requires >=2.2.3,<3')
                    self._version = detected
                record['cli_version'] = self._version
                output, stderr, returncode, process_error = '', '', None, None
                with OpenCodeRequestGate(upstream, record, timeout=self.timeout) as gate:
                    entry['settings'].update(baseURL=gate.base_url, transport='http', encoding='none')
                    config = _config(self.model, self.system_prompt, provider_id, entry)
                    config_path = config_dir / 'opencode.json'
                    config_path.write_text(json.dumps(config, ensure_ascii=False) + '\n')
                    config_path.chmod(0o600)
                    # Use only the isolated global file. Loading it a second
                    # time through OPENCODE_CONFIG would duplicate array fields.
                    command = [binary, 'run', '--standalone', '--format', 'json',
                               '--agent', 'piminer', '--model', self.model + '#' + self.effort,
                               '--title', 'piminer-transport']
                    dispatch_call(record)
                    process = subprocess.Popen(command, cwd=directory / 'work', env=env,
                                               stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                               stderr=subprocess.PIPE, text=True, start_new_session=True)
                    try:
                        output, stderr = process.communicate(prompt, timeout=self.timeout)
                    except BaseException as exc:
                        process_error = exc
                    finally:
                        # Also stop the private server on interruption or CLI
                        # exit: it must not outlive this single controller call.
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        remaining_output, remaining_stderr = process.communicate()
                        if process_error is not None:
                            output, stderr = remaining_output, remaining_stderr
                        returncode = process.returncode
                try:
                    text = _capture_events(record, output, stderr, returncode)
                except Exception:
                    if process_error is None:
                        raise
                if process_error is not None:
                    raise process_error
                if record.get('rejected_requests'):
                    raise RuntimeError('OpenCode attempted a request outside the single-stage boundary')
                record['status'] = 'completed'
                return text
        except BaseException as exc:
            record.update(status='error', error_type=type(exc).__name__)
            raise
        finally:
            record['seconds'] = time.monotonic() - start
            finish_call(record)
