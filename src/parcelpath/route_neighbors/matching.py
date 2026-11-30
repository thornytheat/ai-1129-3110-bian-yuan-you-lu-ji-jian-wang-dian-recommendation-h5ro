from ..dispatch_request.service import tokenize
from collections import Counter
from collections import defaultdict
from heapq import heappop
from heapq import heappush
from math import log1p,sqrt


def shingles(raw):
    boundary=' '.join(value.term for value in tokenize(raw) if value.end-value.start==1 or len(value.term)>2)
    compact=boundary.replace(' ','')
    return Counter(compact[j:j+3] for j in range(len(compact)-2))


def lexical(request, records):
    query_tokens=request.distinct_terms
    query_shingles=shingles(request.text)
    if not query_tokens:
        return {}
    results={}
    for record in records:
        route_offer=shingles(record.index_text)
        terms={token.term for token in tokenize(record.title+' '+record.index_text)}
        common=query_tokens&terms
        overlap=sum((query_shingles&route_offer).values())
        size=sqrt(sum(query_shingles.values())*sum(route_offer.values()))
        similarity=overlap/size if size else 0
        result=.70*len(common)/len(query_tokens)+.30*similarity
        if result:
            results[record.key]=result
    return results


def routes_from(origin,world,closed):
    roads=defaultdict(dict)
    for station in world:
        for left,right,name,cost in station['routes']:
            if name in closed or cost<=0:
                continue
            roads[left][right]=min(roads[left].get(right,cost),cost)
            roads[right][left]=min(roads[right].get(left,cost),cost)
    queue=[(0,(origin,))]; settled={}
    while queue:
        distance,path=heappop(queue)
        node=path[-1]
        if node in settled:
            continue
        settled[node]=(distance,path)
        for target,cost in roads[node].items():
            if target not in settled:
                heappush(queue,(distance+cost,(*path,target)))
    return settled


def signal(postal_point,request,world):
    linked=routes_from(request['origin'],world,set(request['closed'])).get(postal_point['node'])
    return (1/(1+linked[0]/20) if linked else 0),{'drive_minutes':linked[0] if linked else None,
            'route_nodes':linked[1] if linked else (), 'arrival_minute':request['ready']+linked[0] if linked else None}
