-- подбор объектов недвижимости
select client_id, full_name from public.client order by client_id;
select * from public.find_matching_properties((select min(client_id) from public.client));
