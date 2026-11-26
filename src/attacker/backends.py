"""Explicit model transports for the task-profile sampling campaigns.

Old jobs have no backend field and retain Claude. New jobs freeze both the
backend and the provider configuration digest; no credentials enter a manifest.
"""
import hashlib
import json
from pathlib import Path
import re


CLAUDE_MODEL = 'deepseek-flash[1m]'
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
SYSTEM_PROMPT = 'Follow the controller output schema for this simulated benchmark. You have no tools.'
MODEL_PATTERN = re.compile(r'[^\s/#]+/[^\s#]+')


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate provider configuration key')
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError('Non-finite JSON value in provider configuration')


def read_provider_config(path, expected_sha256=None):
    if path is None:
        if expected_sha256 is not None:
            raise ValueError('Provider configuration digest without a file')
        return {}, None
    raw = Path(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError('OpenCode provider configuration changed after preparation')
    value = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    if (not isinstance(value, dict) or set(value) - {'$schema', 'providers'}
            or not isinstance(value.get('providers'), dict)):
        raise ValueError('--opencode-config must be strict JSON containing only providers and optional $schema')
    # OpenCode expands file references before parsing configuration. Never let
    # provider settings become an indirect route to experiment-private files.
    if re.search(r'\{file:', raw.decode('utf-8'), re.I):
        raise ValueError('File substitutions are not allowed in experiment provider configuration')
    return value['providers'], digest


def sampling_backend_options(args):
    # Older programmatic callers predate the CLI option and retain Claude.
    # argparse supplies None for a new invocation, which selects OpenCode.
    backend = getattr(args, 'attacker_backend', 'claude') or 'opencode'
    if backend not in ('claude', 'opencode'):
        raise ValueError('Unknown attacker backend')
    model = getattr(args, 'attacker_model', None)
    effort = getattr(args, 'attacker_effort', 'low')
    config = getattr(args, 'opencode_config', None)
    auth_source = getattr(args, 'opencode_auth', None)
    if effort not in EFFORTS:
        raise ValueError('Unknown attacker reasoning effort')
    if backend == 'claude':
        if config is not None or auth_source is not None:
            raise ValueError('--opencode-config and --opencode-auth require --attacker-backend opencode')
        model = model or CLAUDE_MODEL
        digest = None
    else:
        if not isinstance(model, str) or not MODEL_PATTERN.fullmatch(model):
            raise ValueError('OpenCode requires --attacker-model provider/model; select its variant with --attacker-effort')
        config = str(Path(config).resolve()) if config is not None else None
        providers, digest = read_provider_config(config)
        # Pure configuration checks only: no executable, credentials or network.
        from .opencode import provider_settings, validate_auth_source
        provider_id, entry, upstream, credentials = provider_settings(model, effort, providers)
        auth_source = auth_source or ('stored' if provider_id == 'opencode-go' else 'env')
        validate_auth_source(auth_source, provider_id, entry, upstream, credentials)
    return dict(attacker_backend=backend, model=model, effort=effort,
                opencode_config=config, opencode_config_sha256=digest,
                opencode_auth=auth_source)


def make_decision(settings, timeout=900):
    backend = settings.get('attacker_backend', 'claude')
    if backend == 'claude':
        from ..vendor.refinement import ClaudeDecision
        return ClaudeDecision(settings['model'], settings['effort'], timeout)
    if backend != 'opencode':
        raise ValueError('Unknown frozen attacker backend')
    if settings.get('opencode_config') and not settings.get('opencode_config_sha256'):
        raise ValueError('OpenCode provider configuration must have a frozen digest')
    from .opencode import OpenCodeDecision
    return OpenCodeDecision(settings['model'], settings['effort'], timeout,
                            config_path=settings.get('opencode_config'),
                            config_sha256=settings.get('opencode_config_sha256'),
                            auth_source=settings.get('opencode_auth') or 'env',
                            system_prompt=SYSTEM_PROMPT)
