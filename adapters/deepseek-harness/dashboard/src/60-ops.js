function HealthPanel({ doctor, onAction }) {
  const groups = doctor?.groups || [];
  return h(Card, {
    title: 'Health', sub: `${doctor?.errors || 0} errors · ${doctor?.warnings || 0} warnings`,
    actions: h(Btn, { size: 'sm', icon: 'refresh', onClick: () => onAction({ title: t('Run doctor'), action: 'doctor.run', submit: t('Run doctor') }) }, t('Run doctor')),
  }, groups.length ? h('div', { className: 'hd-list' }, groups.map((group) => h('div', { key: group.check, className: 'hd-list-item' },
    h('span', { className: 'hd-dot hd-dot--' + (group.severity === 'error' ? 'error' : 'warn') }),
    h('div', { className: 'hd-row-main' },
      h('div', { className: 'hd-row-title' }, group.check),
      h('div', { className: 'hd-row-sub', style: { display: 'block' } }, (group.items || []).map((item, i) => h('div', { key: i, className: 'hd-tiny' }, item.message))))))) : h(Empty, null, t('No findings')));
}

function AuditBreak({ b }) {
  return h('div', { className: 'hd-list-item' },
    h('span', { className: 'hd-dot hd-dot--error' }),
    h('div', { className: 'hd-row-main' },
      h('div', { className: 'hd-row-title' }, 'seq ' + b.seq + ' · ' + (b.reason || 'break')),
      h('div', { className: 'hd-row-sub' },
        h('span', null, b.entity), h('span', null, shortId(b.entity_id)), h('span', null, b.actor))));
}

function AuditPanel({ audit }) {
  if (!audit) return h(Card, { title: t('Audit chain') }, h(Empty));
  const breaks = Array.isArray(audit.breaks) ? audit.breaks : [];
  const broken = Number(audit.break_count || 0) > 0;
  return h(Card, { title: t('Audit chain'), sub: `${audit.checked || 0} events checked` },
    h('div', { className: 'hd-inline', style: { marginBottom: 8 } },
      h(Pill, { tone: broken ? 'error' : 'ok', dot: true }, broken ? 'break' : 'intact'),
      h(Pill, null, 'last ok #' + (audit.last_ok_seq ?? '—')),
      broken ? h(Pill, { tone: 'warn' }, 'first break #' + audit.first_break_seq) : null),
    breaks.length ? h('div', { className: 'hd-list' }, breaks.slice(0, 4).map((b) => h(AuditBreak, { key: b.seq, b }))) : h('div', { className: 'hd-muted hd-tiny' }, 'No break in the checked range.'));
}

function ScheduleRow({ row, onAction }) {
  const on = row.enabled === 1 || row.enabled === true;
  return h('div', { className: 'hd-list-item' },
    h('span', { className: 'hd-dot hd-dot--' + (on ? 'ok' : 'quiet') }),
    h('div', { className: 'hd-row-main' },
      h('div', { className: 'hd-row-title' }, `${row.kind} · ${row.cron || '—'}`),
      h('div', { className: 'hd-row-sub' }, h('span', null, row.stage || row.template_id || '—'), h('span', null, 'next ' + fmtTime(row.next_run_at)), h('span', null, 'failures ' + (row.failure_streak || 0)))),
    h(Btn, { size: 'sm', variant: on ? 'ghost' : 'default', onClick: () => onAction({
      title: (on ? 'Disable' : 'Enable') + ' schedule', action: on ? 'schedule.disable' : 'schedule.enable', payload: { id: row.id }, submit: on ? 'Disable' : 'Enable',
    }) }, on ? 'Disable' : 'Enable'));
}

function SchedulesPanel({ schedules, onAction }) {
  const rows = schedules?.rows || [];
  return h(Card, { title: t('Schedules'), sub: `${schedules?.enabled || 0} enabled · ${schedules?.failing || 0} failing` }, rows.length
    ? h('div', { className: 'hd-list' }, rows.slice(0, 8).map((row) => h(ScheduleRow, { key: row.id, row, onAction })))
    : h(Empty, null, 'No schedules'));
}

function OperationRow({ op }) {
  return h('div', { className: 'hd-list-item' },
    h('div', { className: 'hd-row-main' },
      h('div', { className: 'hd-row-title' }, op.title || op.plan || '—'),
      h('div', { className: 'hd-row-sub' },
        h('span', null, op.lane), h('span', null, op.cron || '—'),
        h('span', null, 'next ' + fmtTime(op.next_run_at)), h('span', null, `${op.fired || 0} fired`))),
    h(Pill, { tone: op.enabled ? 'ok' : 'quiet', dot: true }, op.enabled ? 'on' : 'off'));
}

function OperationsPanel({ operations }) {
  const rows = Array.isArray(operations) ? operations : [];
  return h(Card, { title: 'Operations', sub: `${rows.length} recurring` }, rows.length
    ? h('div', { className: 'hd-list' }, rows.slice(0, 8).map((op) => h(OperationRow, { key: op.schedule || op.title, op })))
    : h(Empty, null, 'No operations'));
}

function DriverRow({ driver, onAction }) {
  return h('div', { className: 'hd-list-item' },
    h('div', { className: 'hd-row-main' },
      h('div', { className: 'hd-row-title' }, driver.name),
      h('div', { className: 'hd-row-sub' }, h('span', null, (driver.stages || []).join(', ') || 'no stages'), h('span', { className: 'hd-mono' }, driver.source || '—'))),
    h(Btn, { size: 'sm', onClick: () => onAction({
      title: 'Conformance · ' + driver.name,
      description: 'Runs the driver clause against this harness. It spends real model calls and can take a few minutes.',
      action: 'conformance.run', payload: { driver: driver.name, clauses: 'driver' },
      fields: [{ key: 'confirm', label: 'Type CONFORMANCE to run', type: 'text', required: true }], submit: 'Run conformance',
    }) }, t('Conformance')));
}

function DriversPanel({ drivers, onAction }) {
  return h(Card, { title: t('Drivers'), sub: `${drivers?.length || 0} installed harness drivers` }, drivers?.length
    ? h('div', { className: 'hd-list' }, drivers.map((driver) => h(DriverRow, { key: driver.name, driver, onAction })))
    : h(Empty, null, 'No drivers'));
}

function MetricsPanel({ metrics }) {
  if (!metrics) return h(Card, { title: t('Metrics') }, h(Empty));
  const keys = Object.keys(metrics).filter((k) => metrics[k] && typeof metrics[k] === 'object' && !Array.isArray(metrics[k]));
  return h(Card, { title: t('Metrics'), sub: `window ${metrics.days || 30}d · ${metrics.dept || 'org'}` }, h('div', { className: 'hd-list' }, keys.slice(0, 12).map((key) => h('div', { key, className: 'hd-list-item' },
    h('div', { className: 'hd-row-main' }, h('div', { className: 'hd-inline', style: { justifyContent: 'space-between' } }, h('span', { className: 'hd-tiny hd-strong' }, metricLabel(key)), h('span', { className: 'hd-mono' }, metricValue(key, metrics[key].value))),
      h('div', { className: 'hd-muted hd-tiny' }, metrics[key].n ? 'n=' + metrics[key].n : (metrics[key].counter?.value ?? 'sensor')))))));
}
function ScopesPanel({ scope }) {
  const scopes = scope?.scopes || [];
  return h(Card, { title: t('Scopes'), sub: scope?.fingerprint ? 'fingerprint ' + scope.fingerprint : 'department reach' }, scopes.length
    ? h('div', { className: 'hd-list' }, scopes.map((s) => h('div', { key: s.name, className: 'hd-list-item' },
      h('div', { className: 'hd-row-main' },
        h('div', { className: 'hd-row-title' }, s.name),
        h('div', { className: 'hd-row-sub' }, h('span', null, `${(s.roots || []).length} roots`), h('span', null, `${(s.commands || []).length} commands`), h('span', null, `${(s.read_roots || []).length} read roots`)))))) : h(Empty));
}

function BackupRow({ b }) {
  return h('div', { className: 'hd-list-item' },
    h('div', { className: 'hd-row-main' },
      h('div', { className: 'hd-row-title' }, b.name),
      h('div', { className: 'hd-row-sub' },
        h('span', null, fmtTime(b.mtime)), h('span', null, `${b.files} files`),
        h('span', null, `${(b.bytes / 1024 / 1024).toFixed(1)} MiB`))));
}

function BackupsPanel({ backups, onAction }) {
  return h(Card, {
    title: t('Backups'), sub: `${backups?.length || 0} recent`,
    actions: h(Btn, { size: 'sm', icon: 'plus', onClick: () => onAction({
      title: t('Back up'), description: 'Writes a consistent copy of the instance under its backups directory.',
      action: 'backup.run', payload: { confirm: 'BACKUP' }, submit: t('Back up'),
    }) }, t('Back up')),
  }, backups?.length ? h('div', { className: 'hd-list' }, backups.slice(0, 6).map((b) => h(BackupRow, { key: b.name, b }))) : h(Empty));
}

function IsolationPlanButton() {
  const [state, setState] = React.useState({ open: false, busy: false, data: null, error: null });
  const load = async () => {
    setState((s) => ({ ...s, busy: true, error: null }));
    try {
      const res = await apiPost('isolation.plan', {});
      setState({ open: true, busy: false, data: res.result, error: null });
    } catch (error) {
      setState((s) => ({ ...s, busy: false, error }));
    }
  };
  return h(React.Fragment, null,
    h(Btn, { size: 'sm', icon: 'shield', onClick: load, disabled: state.busy }, state.busy ? 'Planning…' : 'Isolation plan'),
    h(Modal, { open: state.open, title: 'Isolation plan', sub: 'Read-only: prints the root script and ACLs the Chair applies.', onClose: () => setState((s) => ({ ...s, open: false })), footer: h(Btn, { onClick: () => setState((s) => ({ ...s, open: false })) }, t('Close')) },
      h(ErrorBox, { error: state.error }),
      state.data ? h('div', { className: 'hd-grid' },
        h(KV, { rows: [['Agent user', state.data.agent_user || '—'], ['Runner', state.data.runner || '—']] }),
        state.data.root_script ? h('div', null, h('div', { className: 'hd-field-label' }, 'Root script'), h(Pre, { text: state.data.root_script, maxHeight: 360 })) : null) : null));
}

function AutonomyRow({ row }) {
  return h('tr', { className: 'hd-tr' },
    h('td', { className: 'hd-td' }, row.dept),
    h('td', { className: 'hd-td' }, h(Pill, { tone: 'brand' }, row.mode || '—')),
    h('td', { className: 'hd-td' }, row.widen_approver || '—'),
    h('td', { className: 'hd-td' }, 'G' + (row.auto_promote_cap ?? '—')),
    h('td', { className: 'hd-td' }, 'G' + (row.ceo_initial_max ?? '—')),
    h('td', { className: 'hd-td' }, String(row.audit_sample_permille ?? '—')));
}

function AutonomyPanel({ rows }) {
  const list = Array.isArray(rows) ? rows : [];
  return h(Card, { title: 'Autonomy', sub: `${list.length} department policies` }, list.length
    ? h('div', { className: 'hd-table-wrap' }, h('table', { className: 'hd-table' },
      h('thead', null, h('tr', null, ['Dept', 'Mode', 'Widen', 'Auto cap', 'CEO max', 'Samples'].map((c) => h('th', { key: c, className: 'hd-th' }, c)))),
      h('tbody', null, list.map((row) => h(AutonomyRow, { key: row.dept, row })))))
    : h(Empty));
}

function LawPanel() {
  const [state, setState] = React.useState({ open: false, busy: '', data: null, error: null });
  const load = async (id) => {
    setState((s) => ({ ...s, busy: id, error: null }));
    try { const data = await apiGet('law', { id }); setState({ open: true, busy: '', data, error: null }); }
    catch (error) { setState((s) => ({ ...s, busy: '', error })); }
  };
  return h(Card, { title: 'Law', sub: 'The distribution’s own INTENT, BYLAWS and CONTRACT.' },
    h('div', { className: 'hd-inline' }, ['intent', 'bylaws', 'contract'].map((id) => h(Btn, {
      key: id, size: 'sm', icon: 'shield', disabled: Boolean(state.busy), onClick: () => load(id),
    }, state.busy === id ? 'Loading…' : id))),
    h(ErrorBox, { error: state.error }),
    h(Modal, { open: state.open, title: state.data?.path || 'Law', sub: 'Read-only', onClose: () => setState((s) => ({ ...s, open: false })),
      footer: h(Btn, { onClick: () => setState((s) => ({ ...s, open: false })) }, t('Close')) },
      state.data?.markdown ? h(Prose, { text: state.data.markdown, limit: 12000 }) : h(Empty)));
}

function MaintenancePanel({ onAction }) {
  return h(Card, { title: 'Maintenance', sub: 'Chair-only operations. Each writes to the instance and is confirmed.' },
    h('div', { className: 'hd-inline' },
      h(Btn, { icon: 'activity', onClick: () => onAction({
        title: 'Run heartbeat', description: 'Runs the kernel tick now: healing, feedback triggers and due schedules may dispatch work. It is the same tick the timer runs every two minutes.',
        action: 'tick.run', fields: [{ key: 'confirm', label: 'Type RUN TICK', type: 'text', required: true }], submit: 'Run tick', danger: true,
      }) }, 'Run heartbeat'),
      h(Btn, { icon: 'shield', onClick: () => onAction({ title: t('Run doctor'), action: 'doctor.run', submit: t('Run doctor') }) }, t('Run doctor')),
      h(Btn, { icon: 'plus', onClick: () => onAction({ title: 'Back up', description: 'Writes a consistent copy under the instance backups directory.', action: 'backup.run', payload: { confirm: 'BACKUP' }, submit: 'Back up' }) }, t('Back up'))));
}

function GuardsPanel({ guards }) {
  const rows = Array.isArray(guards) ? guards : [];
  return h(Card, { title: t('Incident guards'), sub: `${rows.length} registered` }, rows.length
    ? h('div', { className: 'hd-list' }, rows.map((row) => h('div', { key: row.work_id || row.name, className: 'hd-list-item' },
      h('div', { className: 'hd-row-main' },
        h('div', { className: 'hd-row-title' }, row.name || '—'),
        h('div', { className: 'hd-row-sub' },
          h('span', null, row.check || '—'),
          h('span', null, row.incident || '—'),
          row.timeout ? h('span', null, row.timeout + 's') : null)))))
    : h(Empty, null, t('No guards registered')));
}

function AuthorityPanel({ rows }) {
  const list = Array.isArray(rows) ? rows : [];
  return h(Card, { title: t('Approval authority'), sub: `${list.length} rows` }, list.length
    ? h('div', { className: 'hd-table-wrap' }, h('table', { className: 'hd-table' },
      h('thead', null, h('tr', null, ['Approver', 'Class', 'Up to', 'Reason'].map((c) => h('th', { key: c, className: 'hd-th' }, c)))),
      h('tbody', null, list.map((row, i) => h('tr', { key: (row.approver || '?') + ':' + (row.task_class || '?') + ':' + i, className: 'hd-tr' },
        h('td', { className: 'hd-td' }, row.approver || '—'),
        h('td', { className: 'hd-td' }, row.task_class || '*'),
        h('td', { className: 'hd-td' }, 'G' + (row.max_grade ?? '—')),
        h('td', { className: 'hd-td hd-tiny' }, row.reason || '—'))))))
    : h(Empty, null, t('No authority rows')));
}

/**
 * The widgets the operations page is made of.
 *
 * Each widget names the kernel command it reads, so a widget whose capability the kernel drops
 * is marked unavailable instead of showing an empty card: the page follows the organization as
 * it evolves. Which of the widgets the page shows, and in what order, is the Chair's.
 */
const OPS_WIDGETS = [
  { id: 'maintenance', title: 'Maintenance', command: null, render: (d, act) => h(MaintenancePanel, { onAction: act }) },
  { id: 'health', title: 'Health', command: 'doctor', render: (d, act) => h(HealthPanel, { doctor: d.doctor, onAction: act }) },
  { id: 'audit', title: 'Audit chain', command: 'audit walk', render: (d) => h(AuditPanel, { audit: d.audit }) },
  { id: 'guards', title: 'Incident guards', command: 'guards', render: (d) => h(GuardsPanel, { guards: d.guards }) },
  { id: 'schedules', title: 'Schedules', command: 'schedule list', render: (d, act) => h(SchedulesPanel, { schedules: d.schedules, onAction: act }) },
  { id: 'operations', title: 'Operations', command: 'operation list', render: (d) => h(OperationsPanel, { operations: d.operations }) },
  { id: 'drivers', title: 'Drivers', command: 'drivers', render: (d, act) => h(DriversPanel, { drivers: d.drivers, onAction: act }) },
  { id: 'metrics', title: 'Metrics', command: 'metrics', render: (d) => h(MetricsPanel, { metrics: d.metrics }) },
  { id: 'scopes', title: 'Scopes', command: 'scope', render: (d) => h(ScopesPanel, { scope: d.scope }) },
  { id: 'autonomy', title: 'Autonomy', command: 'charter autonomy', render: (d) => h(AutonomyPanel, { rows: d.autonomy }) },
  { id: 'authority', title: 'Approval authority', command: 'charter authority', render: (d) => h(AuthorityPanel, { rows: d.authority }) },
  { id: 'law', title: 'Law', command: 'law show', render: () => h(LawPanel, null) },
  { id: 'backups', title: 'Backups', command: null, render: (d, act) => h(BackupsPanel, { backups: d.backups, onAction: act }) },
];

const OPS_LAYOUT_KEY = 'holon.ops.layout';

/** The Chair's widget layout: this browser's choice, not instance state. */
function readOpsLayout() {
  try {
    const raw = window.localStorage.getItem(OPS_LAYOUT_KEY);
    const value = raw ? JSON.parse(raw) : null;
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  } catch { return {}; }
}

function writeOpsLayout(layout) {
  try { window.localStorage.setItem(OPS_LAYOUT_KEY, JSON.stringify(layout)); } catch { /* a browser without storage */ }
}

/** The widgets in the Chair's order; a widget the code gained since the layout was saved appears last. */
function orderedWidgets(layout) {
  const known = OPS_WIDGETS.map((widget) => widget.id);
  const order = (Array.isArray(layout?.order) ? layout.order : []).filter((id) => known.includes(id));
  for (const id of known) if (!order.includes(id)) order.push(id);
  return order.map((id) => OPS_WIDGETS.find((widget) => widget.id === id));
}

function WidgetConfig({ layout, onChange, onClose }) {
  const hidden = new Set(Array.isArray(layout?.hidden) ? layout.hidden : []);
  const widgets = orderedWidgets(layout);
  const move = (id, delta) => {
    const next = widgets.slice();
    const index = next.findIndex((widget) => widget.id === id);
    const target = index + delta;
    if (index < 0 || target < 0 || target >= next.length) return;
    const [widget] = next.splice(index, 1);
    next.splice(target, 0, widget);
    onChange({ ...layout, order: next.map((w) => w.id) });
  };
  const toggle = (id, show) => {
    const rest = (Array.isArray(layout?.hidden) ? layout.hidden : []).filter((x) => x !== id);
    onChange({ ...layout, hidden: show ? rest : [...rest, id] });
  };
  return h(Modal, {
    open: true, title: t('Widgets'), sub: t('What the operations page shows, and in what order.'),
    onClose,
    footer: h(React.Fragment, null,
      h(Btn, { onClick: () => { onChange({}); onClose(); } }, t('Reset')),
      h(Btn, { variant: 'primary', onClick: onClose }, t('Done'))),
  }, h('div', { className: 'hd-list' }, widgets.map((widget, index) => h('div', { key: widget.id, className: 'hd-list-item' },
    h('input', { type: 'checkbox', checked: !hidden.has(widget.id), onChange: (e) => toggle(widget.id, e.target.checked) }),
    h('div', { className: 'hd-row-main' },
      h('div', { className: 'hd-row-title' }, widget.title),
      h('div', { className: 'hd-row-sub' }, widget.command || t('the instance'))),
    h('div', { className: 'hd-inline' },
      h(Btn, { size: 'sm', disabled: index === 0, onClick: () => move(widget.id, -1) }, '↑'),
      h(Btn, { size: 'sm', disabled: index === widgets.length - 1, onClick: () => move(widget.id, 1) }, '↓'))))));
}

function OpsPage({ onAction }) {
  const { data, error, loading, reload } = useApi('ops', {}, { poll: 30000 });
  const { data: catalogue } = useSharedApi('commands', {}, { poll: 0 });
  const [layout, setLayout] = React.useState(() => readOpsLayout());
  const [configuring, setConfiguring] = React.useState(false);
  if (!data && loading) return h(Loading, null);
  if (!data) return h('div', { className: 'hd-page' }, h(ErrorBox, { error, onRetry: reload }));
  const act = (spec) => onAction({ ...spec, after: () => { reload(); if (spec.after) spec.after(); } });
  const hidden = new Set(Array.isArray(layout.hidden) ? layout.hidden : []);
  const offered = new Set((catalogue?.commands || []).map((command) => command.command));
  const widgets = orderedWidgets(layout).filter((widget) => !hidden.has(widget.id));
  const change = (next) => { setLayout(next); writeOpsLayout(next); };
  return h('div', { className: 'hd-page' },
    h(PageHead, { title: t('Operations'), sub: 'Health, audit, schedules, drivers, scopes and backups in one operating surface.', actions: h(React.Fragment, null,
      h(Btn, { icon: 'plus', size: 'sm', onClick: () => onAction({
        command: 'schedule add', title: t('New schedule'),
        description: 'Adds a schedule: what it wakes, its cron expression and the stage or plan it serves.',
      }) }, t('New schedule')),
      h(Btn, { icon: 'plus', size: 'sm', onClick: () => onAction({
        command: 'operation add', title: t('New operation'),
        description: 'Adds a recurring operation for a department: its intent, its cadence, its lane and what it delivers.',
      }) }, t('New operation')),
      h(Btn, { icon: 'settings', size: 'sm', onClick: () => setConfiguring(true) }, t('Widgets')),
      h(IsolationPlanButton, null), h(Btn, { icon: 'refresh', size: 'sm', onClick: reload }, t('Refresh'))) }),
    h(ErrorBox, { error, onRetry: reload }),
    h(ErrorBox, { error: degradationError(data) }),
    configuring ? h(WidgetConfig, { layout, onChange: change, onClose: () => setConfiguring(false) }) : null,
    h('div', { className: 'hd-grid', style: { gridTemplateColumns: 'repeat(auto-fit,minmax(320px,1fr))' } },
      widgets.map((widget) => (widget.command && !offered.has(widget.command)
        ? h(Card, { key: widget.id, title: widget.title, sub: widget.command }, h(Empty, null, t('The kernel no longer offers this.')))
        : widget.render(data, act)))));
}
