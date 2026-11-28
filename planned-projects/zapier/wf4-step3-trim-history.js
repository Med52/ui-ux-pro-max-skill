// Code by Zapier -> Run JavaScript
// Input Data: history = {{2. Coaching History}}
// Keeps only the most recent entries so the Airtable field and the Claude prompt stay small.
const MAX_ENTRIES = 3;
const MAX_CHARS = 6000;
const entries = String(inputData.history || '').split('\n---\n').map(s => s.trim()).filter(Boolean);
let kept = entries.slice(-MAX_ENTRIES).join('\n---\n');
if (kept.length > MAX_CHARS) kept = kept.slice(kept.length - MAX_CHARS);
output = { trimmed_history: kept, entries_kept: Math.min(entries.length, MAX_ENTRIES) };
