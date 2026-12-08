-- функция подбора объектов недвижимости по требованиям клиента (fr-04)

create or replace function find_matching_properties(
    p_client_id integer
)
returns table (
    requirement_id integer,
    property_id integer,
    address varchar(300),
    district varchar(120),
    area numeric(10, 2),
    room_count integer,
    price numeric(15, 2)
)
language sql
stable
as $$
    select cr.requirement_id, p.property_id, p.address, p.district, p.area, p.room_count, p.price
    from client_requirement cr
    join property p
        on (cr.district is null or p.district = cr.district)
        and (cr.price_from is null or p.price >= cr.price_from)
        and (cr.price_to is null or p.price <= cr.price_to)
        and (cr.area_from is null or p.area >= cr.area_from)
        and (cr.area_to is null or p.area <= cr.area_to)
        and (cr.room_count is null or p.room_count = cr.room_count)
    where cr.client_id = p_client_id
        and p.status = 'available'
    order by cr.requirement_id, p.price;
$$;
