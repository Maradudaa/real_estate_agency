-- назначение показа недвижимости
create or replace procedure public.schedule_viewing(
    p_client_id integer,
    p_property_id integer,
    p_scheduled_at timestamp
)
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_current_employee_id integer;
    v_status varchar(30);
    v_employee_id integer;
begin
    v_current_employee_id := public.current_employee_id();
    if v_current_employee_id is null or not exists (
        select 1 from public.employee
        where employee_id = v_current_employee_id
          and role = 'realtor'
          and is_active = true
    ) then
        raise exception 'Доступ разрешён только активному риелтору';
    end if;
    if not exists (
        select 1 from public.client
        where client_id = p_client_id
          and responsible_employee_id = v_current_employee_id
    ) then
        raise exception 'Клиент не найден или не закреплён за текущим риелтором';
    end if;
    select status, responsible_employee_id
      into v_status, v_employee_id
    from public.property
    where property_id = p_property_id
    for update;

    if not found or v_employee_id is distinct from v_current_employee_id then
        raise exception 'Объект не найден или не закреплён за текущим риелтором';
    end if;

    if v_status is distinct from 'available' then
        raise exception 'Объект недоступен для показа';
    end if;

    if p_scheduled_at is null or p_scheduled_at <= current_timestamp then
        raise exception 'Дата показа должна быть в будущем';
    end if;

    insert into public.viewing (
        client_id, property_id, employee_id, scheduled_at, status
    ) values (
        p_client_id, p_property_id, v_current_employee_id,
        p_scheduled_at, 'scheduled'
    );
end;
$$;

-- открытие сделки и резервирование недвижимости
create or replace procedure public.open_deal(
    p_client_id integer,
    p_property_id integer
)
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_current_employee_id integer;
    v_status varchar(30);
    v_employee_id integer;
begin
    v_current_employee_id := public.current_employee_id();
    if v_current_employee_id is null or not exists (
        select 1 from public.employee
        where employee_id = v_current_employee_id
          and role = 'realtor'
          and is_active = true
    ) then
        raise exception 'Доступ разрешён только активному риелтору';
    end if;

    if not exists (
        select 1 from public.client
        where client_id = p_client_id
          and responsible_employee_id = v_current_employee_id
    ) then
        raise exception 'Клиент не найден или не закреплён за текущим риелтором';
    end if;

    select status, responsible_employee_id
      into v_status, v_employee_id
    from public.property
    where property_id = p_property_id
    for update;

    if not found or v_employee_id is distinct from v_current_employee_id then
        raise exception 'Объект не найден или не закреплён за текущим риелтором';
    end if;

    if v_status is distinct from 'available' then
        raise exception 'Объект недоступен для открытия сделки';
    end if;

    if exists (
        select 1 from public.deal
        where property_id = p_property_id
          and stage not in ('closed', 'cancelled')
    ) then
        raise exception 'Для объекта уже существует активная сделка';
    end if;

    insert into public.deal (
        client_id, property_id, employee_id, stage
    ) values (
        p_client_id, p_property_id, v_current_employee_id, 'negotiation'
    );

    update public.property
    set status = 'reserved'
    where property_id = p_property_id;
end;
$$;

-- завершение сделки
create or replace procedure public.close_deal(
    p_deal_id integer,
    p_final_price numeric(15, 2)
)
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_current_employee_id integer;
    v_property_id integer;
    v_client_id integer;
    v_deal_employee_id integer;
    v_stage varchar(50);
    v_property_status varchar(30);
    v_property_employee_id integer;
begin
    v_current_employee_id := public.current_employee_id();
    if v_current_employee_id is null or not exists (
        select 1 from public.employee
        where employee_id = v_current_employee_id
          and role = 'realtor'
          and is_active = true
    ) then
        raise exception 'Доступ разрешён только активному риелтору';
    end if;
    select property_id into v_property_id
    from public.deal
    where deal_id = p_deal_id;

    if not found then
        raise exception 'Сделка не найдена';
    end if;

    select status, responsible_employee_id
      into v_property_status, v_property_employee_id
    from public.property
    where property_id = v_property_id
    for update;

    if not found then
        raise exception 'Объект недвижимости не найден';
    end if;

    select stage, employee_id, client_id
      into v_stage, v_deal_employee_id, v_client_id
    from public.deal
    where deal_id = p_deal_id and property_id = v_property_id
    for update;

    if not found then
        raise exception 'Сделка была изменена; повторите операцию';
    end if;

    if v_deal_employee_id is distinct from v_current_employee_id
       or v_property_employee_id is distinct from v_current_employee_id
       or not exists (
           select 1 from public.client
           where client_id = v_client_id
             and responsible_employee_id = v_current_employee_id
       ) then
        raise exception 'Нет доступа к этой сделке или связанным данным';
    end if;

    if v_stage is distinct from 'documents' then
        raise exception 'Завершить можно только сделку на этапе оформления документов';
    end if;

    if v_property_status is distinct from 'reserved' then
        raise exception 'Объект не зарезервирован для продажи';
    end if;

    if p_final_price is null or p_final_price <= 0 then
        raise exception 'Итоговая цена должна быть положительной';
    end if;

    update public.deal
    set stage = 'closed',
        closed_at = current_timestamp,
        final_price = p_final_price,
        result = 'successful'
    where deal_id = p_deal_id;

    update public.property
    set status = 'sold'
    where property_id = v_property_id;
end;
$$;

-- отмена сделки
create or replace procedure public.cancel_deal(
    p_deal_id integer
)
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_current_employee_id integer;
    v_property_id integer;
    v_client_id integer;
    v_deal_employee_id integer;
    v_stage varchar(50);
    v_property_status varchar(30);
    v_property_employee_id integer;
begin
    v_current_employee_id := public.current_employee_id();
    if v_current_employee_id is null or not exists (
        select 1 from public.employee
        where employee_id = v_current_employee_id
          and role = 'realtor'
          and is_active = true
    ) then
        raise exception 'Доступ разрешён только активному риелтору';
    end if;

    select property_id into v_property_id
    from public.deal
    where deal_id = p_deal_id;

    if not found then
        raise exception 'Сделка не найдена';
    end if;

    select status, responsible_employee_id
      into v_property_status, v_property_employee_id
    from public.property
    where property_id = v_property_id
    for update;

    if not found then
        raise exception 'Объект недвижимости не найден';
    end if;

    select stage, employee_id, client_id
      into v_stage, v_deal_employee_id, v_client_id
    from public.deal
    where deal_id = p_deal_id and property_id = v_property_id
    for update;

    if not found then
        raise exception 'Сделка была изменена; повторите операцию';
    end if;

    if v_deal_employee_id is distinct from v_current_employee_id
       or v_property_employee_id is distinct from v_current_employee_id
       or not exists (
           select 1 from public.client
           where client_id = v_client_id
             and responsible_employee_id = v_current_employee_id
       ) then
        raise exception 'Нет доступа к этой сделке или связанным данным';
    end if;

    if v_stage not in ('negotiation', 'documents') then
        raise exception 'Нельзя отменить завершённую или отменённую сделку';
    end if;

    if v_property_status is distinct from 'reserved' then
        raise exception 'Объект не находится в резервировании';
    end if;

    update public.deal
    set stage = 'cancelled',
        result = 'cancelled',
        closed_at = current_timestamp,
        final_price = null
    where deal_id = p_deal_id;

    update public.property
    set status = 'available'
    where property_id = v_property_id;
end;
$$;

-- переход сделки к оформлению документов
create or replace procedure public.advance_deal(p_deal_id integer)
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_current_employee_id integer;
    v_property_id integer;
    v_client_id integer;
    v_deal_employee_id integer;
    v_property_employee_id integer;
    v_stage varchar(50);
    v_property_status varchar(30);
begin
    v_current_employee_id := public.current_employee_id();

    if v_current_employee_id is null or not exists (
        select 1 from public.employee
        where employee_id = v_current_employee_id
          and role = 'realtor'
          and is_active = true
    ) then
        raise exception 'Доступ разрешён только активному риелтору';
    end if;

    select property_id into v_property_id
    from public.deal
    where deal_id = p_deal_id;

    if not found then
        raise exception 'Сделка не найдена';
    end if;

    select status, responsible_employee_id
    into v_property_status, v_property_employee_id
    from public.property
    where property_id = v_property_id
    for update;

    if not found then
        raise exception 'Объект недвижимости не найден';
    end if;

    select stage, employee_id, client_id
    into v_stage, v_deal_employee_id, v_client_id
    from public.deal
    where deal_id = p_deal_id and property_id = v_property_id
    for update;

    if not found then
        raise exception 'Сделка была изменена; повторите операцию';
    end if;

    if v_deal_employee_id is distinct from v_current_employee_id
       or v_property_employee_id is distinct from v_current_employee_id
       or not exists (
           select 1 from public.client
           where client_id = v_client_id
             and responsible_employee_id = v_current_employee_id
       ) then
        raise exception 'Нет доступа к этой сделке или связанным данным';
    end if;

    if v_stage is distinct from 'negotiation' then
        raise exception 'Переход доступен только с этапа переговоров';
    end if;

    if v_property_status is distinct from 'reserved' then
        raise exception 'Объект не находится в резервировании';
    end if;

    update public.deal
    set stage = 'documents'
    where deal_id = p_deal_id;
end;
$$;

-- переназначение ответственного сотрудника
create or replace procedure public.reassign_responsible(
    p_entity_type text,
    p_record_id integer,
    p_new_employee_id integer
)
language plpgsql
security definer
set search_path = pg_catalog, pg_temp
as $$
declare
    v_manager_id integer;
    v_property_id integer;
    v_client_id integer;
    v_stage varchar(50);
    v_actual_property_id integer;
    v_actual_client_id integer;
begin
    v_manager_id := public.current_employee_id();

    if v_manager_id is null or not exists (
        select 1 from public.employee
        where employee_id = v_manager_id
          and role = 'manager'
          and is_active = true
    ) then
        raise exception 'Доступ разрешён только активному руководителю';
    end if;

    if p_entity_type is null or p_record_id is null or p_new_employee_id is null then
        raise exception 'Необходимо указать тип записи и идентификаторы';
    end if;

    if not exists (
        select 1 from public.employee
        where employee_id = p_new_employee_id
          and role = 'realtor'
          and is_active = true
    ) then
        raise exception 'Новый ответственный должен быть активным риелтором';
    end if;

    if p_entity_type = 'client' then
        perform 1 from public.client
        where client_id = p_record_id for update;
        if not found then
            raise exception 'Клиент не найден';
        end if;

        if exists (
            select 1 from public.deal
            where client_id = p_record_id
              and stage in ('negotiation', 'documents')
        ) or exists (
            select 1 from public.viewing
            where client_id = p_record_id
              and status = 'scheduled'
        ) then
            raise exception 'Нельзя переназначить клиента с активной сделкой или назначенным показом';
        end if;

        update public.client
        set responsible_employee_id = p_new_employee_id
        where client_id = p_record_id
          and responsible_employee_id is distinct from p_new_employee_id;

    elsif p_entity_type = 'property' then
        perform 1 from public.property
        where property_id = p_record_id for update;
        if not found then
            raise exception 'Объект недвижимости не найден';
        end if;

        if exists (
            select 1 from public.deal
            where property_id = p_record_id
              and stage in ('negotiation', 'documents')
        ) or exists (
            select 1 from public.viewing
            where property_id = p_record_id
              and status = 'scheduled'
        ) then
            raise exception 'Нельзя переназначить объект с активной сделкой или назначенным показом';
        end if;

        update public.property
        set responsible_employee_id = p_new_employee_id
        where property_id = p_record_id
          and responsible_employee_id is distinct from p_new_employee_id;

    elsif p_entity_type = 'deal' then
        select property_id, client_id
        into v_property_id, v_client_id
        from public.deal
        where deal_id = p_record_id;
        if not found then
            raise exception 'Сделка не найдена';
        end if;

        perform 1 from public.property
        where property_id = v_property_id for update;
        if not found then
            raise exception 'Объект недвижимости не найден';
        end if;

        perform 1 from public.client
        where client_id = v_client_id for update;
        if not found then
            raise exception 'Клиент не найден';
        end if;

        select stage, property_id, client_id
        into v_stage, v_actual_property_id, v_actual_client_id
        from public.deal
        where deal_id = p_record_id
        for update;
        if not found or v_actual_property_id is distinct from v_property_id
                     or v_actual_client_id is distinct from v_client_id then
            raise exception 'Связанные данные сделки изменились; повторите операцию';
        end if;

        if v_stage not in ('negotiation', 'documents') then
            raise exception 'Переназначить можно только активную сделку';
        end if;

        if exists (
            select 1 from public.deal
            where deal_id <> p_record_id
              and stage in ('negotiation', 'documents')
              and (client_id = v_client_id or property_id = v_property_id)
        ) or exists (
            select 1 from public.viewing
            where status = 'scheduled'
              and (client_id = v_client_id or property_id = v_property_id)
        ) then
            raise exception 'Сделка связана с другими активными операциями';
        end if;

        update public.client
        set responsible_employee_id = p_new_employee_id
        where client_id = v_client_id
          and responsible_employee_id is distinct from p_new_employee_id;

        update public.property
        set responsible_employee_id = p_new_employee_id
        where property_id = v_property_id
          and responsible_employee_id is distinct from p_new_employee_id;

        update public.deal
        set employee_id = p_new_employee_id
        where deal_id = p_record_id
          and employee_id is distinct from p_new_employee_id;

    else
        raise exception 'Неизвестный тип записи: %', p_entity_type;
    end if;
end;
$$;
