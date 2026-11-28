// Code by Zapier -> Run JavaScript
// Input Data: raw = {{4. Content Text}}   review_all = "yes" while you are piloting (instructor approves every message)
let text = String(inputData.raw || '').replace(/```json|```/g, '').trim();
let data;
try {
  data = JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1));
} catch (err) {
  throw new Error('Claude did not return valid JSON: ' + err.message);
}
const feedback = String(data.feedback || '').trim();
const needsReview = data.needs_instructor_review === true || String(inputData.review_all || '').toLowerCase() === 'yes' || !feedback;
output = {
  feedback,
  history_entry: String(data.history_note || feedback).trim().slice(0, 1500),
  route: needsReview ? 'instructor_review' : 'auto_send',
  review_reason: String(data.review_reason || (needsReview ? 'Pilot mode: instructor reviews every message.' : '')),
};
