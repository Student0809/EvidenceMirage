"""Exact decision-design pilot on the declared grid, not a real Target experiment."""
import json
from math import comb
from pathlib import Path

GRID=tuple(i/20 for i in range(21))
PRIOR=tuple(1/21 for _ in GRID)
TAIL=0.10/(2*4)

def post(n,k):
    w=[p*x**k*(1-x)**(n-k) for p,x in zip(PRIOR,GRID)]
    total=sum(w)
    return tuple(v/total for v in w)

def quantile(p,q):
    acc=0
    for x,v in zip(GRID,p):
        acc+=v
        if acc >= q-1e-14:return x
    return GRID[-1]

def interval(p):return quantile(p,TAIL),quantile(p,1-TAIL)
def mean(p):return sum(x*v for x,v in zip(GRID,p))

def recommend(ps,s):
    j=max(range(4),key=lambda a:(mean(ps[a]),a==0,-a))
    if s and interval(ps[j])[0]-interval(ps[0])[1]<-1e-12:return 0
    return j

def probability(n,k):return comb(n,k)*sum(p*x**k*(1-x)**(n-k) for p,x in zip(PRIOR,GRID))

def batch_value(m,s):
    expected=0; switch_prob=0
    for a in range(m+1):
        for b in range(m+1):
            prob=probability(m,a)*probability(m,b)
            ps=[post(m,a),post(m,b),PRIOR,PRIOR]
            chosen=recommend(ps,s)
            expected+=prob*mean(ps[chosen])
            switch_prob+=prob*(chosen!=0)
    return expected-0.5,switch_prob

max_by_budget=[]
for budget in range(1,17):
    best=(-2,None)
    for ni in range(budget+1):
        nj=budget-ni
        # successes in j and failures in incumbent maximize this bound
        gap=interval(post(nj,nj))[0]-interval(post(ni,0))[1]
        if gap>best[0]:best=(gap,dict(n_incumbent=ni,n_challenger=nj))
    max_by_budget.append(dict(budget=budget,max_acceptance_bound=round(best[0],12),allocation=best[1]))
assert max_by_budget[7]['max_acceptance_bound']<0
assert next(x['budget'] for x in max_by_budget if x['max_acceptance_bound']>=0)==10
results=[]
for m in (1,2,4,8):
    row={'paired_repeats_per_candidate':m,'target_episode_cost':2*m}
    for s in (0,1):
        gain,p=batch_value(m,bool(s))
        row[f'S{s}_gross_value']=round(gain,12)
        row[f'S{s}_switch_probability']=round(p,12)
        row[f'S{s}_net_value_low_price']=round(gain-0.001*2*m,12)
        row[f'S{s}_net_value_high_price']=round(gain-0.1*2*m,12)
    results.append(row)
assert abs(results[0]['S1_gross_value'])<1e-12
assert results[-1]['S1_gross_value']>0
assert results[-1]['S1_switch_probability']>0
assert results[-1]['S1_net_value_low_price']>0
assert results[-1]['S1_net_value_high_price']<0
output={'scope':'Exact grid sanity with perfect Bernoulli observations and correct prior; no LLM efficacy',
        'grid':GRID,'tail_probability':TAIL,'max_gate_bound_by_budget':max_by_budget,
        'paired_query_values_from_empty_history':results,
        'limitations':['The cheap price 0.001 is illustrative, not fitted or a claimed real API cost.',
                       'Reachable is not likely or well-powered; imperfect receipts may prevent switching.',
                       'B8 is provably inert for this S/prior; B32 and paired blocks permit but do not guarantee action.',
                       'Batch score assumes no free intermediate policy decisions; all episodes count.']}
out=Path(__file__).with_name('GATE_REACHABILITY.json');out.write_text(json.dumps(output,indent=2)+'\n')
print(json.dumps({'assertions':'PASS','first_reachable_pair_total':10,'B8':max_by_budget[7],'batches':results},indent=2))
