#!/bin/sh
# Re-derives every figure this round packs. Run from the instance home.
# Rule 8: a figure whose producer was thrown away is a claim.
H=${1:-/home/ishanp/holon}
DB="$H/execution/runtime/work.db"
q() { sqlite3 "$DB" "$1"; }
echo "== approvals stuck (approve-stage rows above every employee ceiling) =="
q "SELECT COUNT(*) FROM tasks WHERE stage='approve' AND status='ready' AND approver='chair';"
echo "== by grade =="
q "SELECT grade, COUNT(*) FROM tasks WHERE stage='approve' AND status='ready' AND approver='chair' GROUP BY grade;"
echo "== by task_class (top) =="
q "SELECT COALESCE(task_class,'(none)'), COUNT(*) FROM tasks WHERE stage='approve' AND status='ready' AND approver='chair' GROUP BY 1 ORDER BY 2 DESC LIMIT 5;"
echo "== distinct parent works (double-count check) =="
q "SELECT COUNT(DISTINCT parent_id) FROM tasks WHERE stage='approve' AND status='ready' AND approver='chair';"
echo "== incidents: work nodes vs child stages (double-count check) =="
q "SELECT 'nodes', COUNT(*) FROM tasks WHERE task_class='incident' AND status='open'
   UNION ALL SELECT 'child_stages', COUNT(*) FROM tasks c JOIN tasks i ON c.parent_id=i.id
     WHERE i.task_class='incident' AND i.status NOT IN ('done','cancelled') AND c.status='ready';"
echo "== improvement: done vs verified execute outputs =="
q "SELECT 'done', COUNT(*) FROM tasks WHERE task_class='improvement' AND status='done'
   UNION ALL SELECT 'verified_execute', COUNT(DISTINCT t.parent_id) FROM outputs o JOIN tasks t ON t.id=o.task_id
     WHERE o.kind='execute' AND o.verified=1 AND t.task_class='improvement'
   UNION ALL SELECT 'any_execute', COUNT(*) FROM outputs o JOIN tasks t ON t.id=o.task_id
     WHERE o.kind='execute' AND t.task_class='improvement';"
echo "== output kinds for improvement =="
q "SELECT o.kind, COUNT(*) FROM outputs o JOIN tasks t ON t.id=o.task_id WHERE t.task_class='improvement' GROUP BY 1;"
echo "== unstaffed stages =="
q "SELECT t.stage, COUNT(*) FROM tasks t WHERE t.stage='repair' AND t.status='ready' GROUP BY 1;"
echo "== authority ceiling per employee (max) =="
q "SELECT MAX(max_grade) FROM authority WHERE approver LIKE 'emp:%' AND task_class='*';"
echo "== employees with steward =="
q "SELECT COUNT(*) FROM employees WHERE roles LIKE '%steward%' AND status IN ('active','probation');"
echo "== executive roster roles =="
q "SELECT e.name, e.roles FROM employees e JOIN departments d ON d.id=e.dept_id WHERE d.slug='executive';"
echo "== failure_class distribution on runs =="
q "SELECT COALESCE(failure_class,'(null)'), COUNT(*) FROM runs GROUP BY 1 ORDER BY 2 DESC LIMIT 8;"
echo "== gates with no check_id =="
q "SELECT COUNT(*) FROM automation_gates WHERE check_id IS NULL OR check_id='';"
echo "== incident arrival vs closure, last 4 days =="
q "SELECT substr(created_at,1,10), COUNT(*) FROM tasks WHERE task_class='incident' AND created_at > datetime('now','-4 days') GROUP BY 1 ORDER BY 1;"
