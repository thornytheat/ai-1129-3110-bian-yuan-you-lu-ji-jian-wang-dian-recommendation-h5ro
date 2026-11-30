def screen(postal_point,request,context):
    arrival=context['arrival_minute']
    return [reason for passed,reason in [(arrival is not None,'停运后无可达路'),(arrival is not None and arrival+10<postal_point['cutoff'],'十分钟交接后错过班次'),
             (request['parcel'] in postal_point['types'],'站点不接收该件类'),(request['weight']<=postal_point['capacity'],'重量超限'),(postal_point['fee']<=request['max_cost'],'超预算')] if not passed]


def collection_requirements(postal_point, parcel_requirements, context):
    arrival=context['arrival_minute']
    return {'missed_cutoff_minutes':max(0,arrival+11-postal_point['cutoff']) if arrival is not None else None,
            'capacity_left_g':postal_point['capacity']-parcel_requirements['weight'],'cutoff_minute':postal_point['cutoff'],
            'paused_segments':list(parcel_requirements['closed']),'handling_class':postal_point['types']}
