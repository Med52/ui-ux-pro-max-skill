// Code by Zapier -> Run JavaScript
// Input Data:  raw = {{2. Content Text}}   roster = comma-separated team emails, e.g. ana@acme.com, li@acme.com
const clean = v => String(v == null ? '' : v).replace(/[\r\n]+/g, ' ').trim();
let text = String(inputData.raw || '').replace(/```json|```/g, '').trim();
const first = text.indexOf('{');
const last = text.lastIndexOf('}');
let data;
try {
  data = JSON.parse(text.slice(first, last + 1));
} catch (err) {
  throw new Error('Claude did not return valid JSON. Re-run the Zap or raise Max Tokens. Details: ' + err.message);
}

const roster = String(inputData.roster || '').toLowerCase().split(',').map(s => s.trim()).filter(Boolean);
const tasks = (Array.isArray(data.tasks) ? data.tasks : []).map(t => {
  const owner = clean(t.owner_email).toLowerCase();
  const due = clean(t.due_date);
  const ownerOk = roster.includes(owner);
  const dueOk = /^\d{4}-\d{2}-\d{2}$/.test(due) && !isNaN(Date.parse(due));
  const priority = ['High', 'Medium', 'Low'].includes(clean(t.priority)) ? clean(t.priority) : 'Medium';
  const flag = !ownerOk || !dueOk || t.needs_clarification === true;
  return {
    title: (flag ? '[NEEDS CLARIFICATION] ' : '') + clean(t.title).slice(0, 200),
    owner_email: ownerOk ? owner : '',
    due_date: dueOk ? due : '',
    priority,
  };
});

output = {
  summary: clean(data.summary).slice(0, 1500),
  sensitive: data.contains_sensitive === true ? 'yes' : 'no',
  task_count: tasks.length,
  task_list_text: tasks.map(t => `- ${t.title} (${t.owner_email || 'Unassigned'}, due ${t.due_date || 'TBD'}, ${t.priority})`).join('\n'),
  tasks, // array of objects -> Zapier line items for Looping
};
