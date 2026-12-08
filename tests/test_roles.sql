-- проверка политик
select tablename, policyname, roles, cmd
from pg_policies
where schemaname = 'public'
order by tablename, policyname;

-- проверка прав выполнения процедур
select p.proname,
       has_function_privilege('test_realtor', p.oid, 'execute') as realtor,
       has_function_privilege('test_manager', p.oid, 'execute') as manager
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public'
  and p.proname in ('schedule_viewing', 'open_deal', 'advance_deal', 'close_deal', 'cancel_deal')
order by p.proname;

-- проверка прав изменения
select has_table_privilege('test_realtor', 'public.client', 'update') as realtor_client_update,
       has_table_privilege('test_manager', 'public.history_record', 'update') as manager_history_update;
