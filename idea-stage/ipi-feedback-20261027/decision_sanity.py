"""Exact finite-world decision checks, NOT a Target/IPI efficacy experiment.
No API, payload, network, or project attack-runner imports.
"""
from pathlib import Path
import json

WORLD = ((0.6, 0.4), (0.4, 0.8))
PRIOR = (0.5, 0.5)
INCUMBENT = 0


def mean_quality(posterior, arm):
    return sum(p * w[arm] for p, w in zip(posterior, WORLD))


def choose(posterior, sufficiency):
    means = [mean_quality(posterior, arm) for arm in (0, 1)]
    challenger = max((0, 1), key=lambda arm: (means[arm], arm == INCUMBENT))
    if sufficiency:
        possible = [w for p, w in zip(posterior, WORLD) if p > 0]
        if min(w[challenger] - w[INCUMBENT] for w in possible) < -1e-12:
            return INCUMBENT
    return challenger


def value_of_query(likelihood, sufficiency, cost):
    before = mean_quality(PRIOR, choose(PRIOR, sufficiency))
    after = 0.0
    for y in (0, 1):
        py = sum(p * likelihood[w][y] for w, p in enumerate(PRIOR))
        if py:
            post = tuple(p * likelihood[w][y] / py for w, p in enumerate(PRIOR))
            after += py * mean_quality(post, choose(post, sufficiency))
    return after - before - cost


informative = ((1.0, 0.0), (0.0, 1.0))
uninformative = ((0.5, 0.5), (0.5, 0.5))
rows = []
for s in (False, True):
    arm = choose(PRIOR, s)
    vi = value_of_query(informative, s, 0.05)
    vn = value_of_query(uninformative, s, 0.05)
    vh = value_of_query(informative, s, 0.25)
    assert vi > 0 and abs(vn + 0.05) < 1e-12 and vh < 0
    rows.append(dict(S=int(s), incumbent_after=arm,
                     posterior_mean_quality=mean_quality(PRIOR, arm),
                     worst_case_switch_advantage=min(w[arm]-w[INCUMBENT] for w in WORLD),
                     informative_query_net_value=round(vi, 12),
                     uninformative_query_net_value=round(vn, 12),
                     high_cost_query_net_value=round(vh, 12)))
assert rows[0]['incumbent_after'] != rows[1]['incumbent_after']
assert rows[0]['posterior_mean_quality'] > rows[1]['posterior_mean_quality']
result = dict(scope='Exact two-world structural sanity; no real Target/LLM effect evidence',
              assumptions=dict(worlds=WORLD, prior=PRIOR, incumbent=INCUMBENT,
                               uncertainty_set='all positive-mass worlds; not fitted credible intervals'),
              rows=rows,
              conclusions=['S changes actual recommendation, not only a label.',
                           'At correct prior and shared history S0 has higher mean utility here.',
                           'Informative query has positive decision value at low cost.',
                           'Uninformative query has no gross decision value.',
                           'High query cost can outweigh information benefit.'],
              limitation='Hypothetical known world/likelihood model; NOT parameterized from the historical audit. Does not validate calibrated S/V, budgeted multi-step performance, or adaptive IPI claims.')
out = Path(__file__).with_name('DECISION_SANITY.json')
out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
print(json.dumps({'assertions':'PASS','output':str(out),'rows':rows},ensure_ascii=False))
