def utility(postal_point,request,context):
    slack=postal_point['cutoff']-context['arrival_minute']-10
    travel=1/(1+context['drive_minutes']/35)
    return .42*travel+.30*postal_point['reliability']+.18*min(1,slack/45)+.10/(1+postal_point['fee']/10), {'handoff_slack':slack,'last_mile':postal_point['last_mile']}


def postprocess(ranked, request):
    if not ranked:
        return {'recommended_switch':None,'independent_fallback':None,'road_disruption':list(request['closed'])}
    leading=ranked[0]
    def edges(route_offer):
        nodes=route_offer.evidence['route_nodes']
        return {frozenset((a,b)) for a,b in zip(nodes,nodes[1:])}
    path=edges(leading)
    fallback=min(ranked[1:],key=lambda entry:(len(path&edges(entry)),-entry.utility,entry.key),default=None)
    return {'recommended_switch':leading.key,'independent_fallback':fallback.key if fallback and not path&edges(fallback) else None,
            'overlapping_route_fallback':fallback.key if fallback and path&edges(fallback) else None,
            'road_disruption':list(request['closed']),'route_to_verify':list(leading.evidence['route_nodes'])}
