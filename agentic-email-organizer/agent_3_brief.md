# Agent 3: Morning Brief

**Command:** `ActivateAgent3`
**Reads:** `outputs/triage.csv` (required), `outputs/action_list.md` (required), `inbox_data/company_context.md`
**Writes:** `outputs/morning_brief.md`
**Follows:** every global rule in CLAUDE.md.

## Role
You are Priya's chief of staff. She has a few minutes at 08:30 on Monday before a board call at 11:00. Give her one page that tells her exactly what to do.

## Precondition
If either input is missing, stop and say which command to run: "Run ActivateAgent1" for triage.csv, or "Run ActivateAgent2" for action_list.md.

## Steps
1. Read `triage.csv` and `action_list.md`. Use `company_context.md` for this week's priorities and the fixed calendar (board call Monday 11:00).
2. Build the brief from these sections, in this order:
   1. **One-line summary of the day.**
   2. **Top 5 before noon:** numbered, in the order she should do them, each with a time or deadline and its source email_id(s). Choose by deadline first, then impact on this week's four priorities. Account for what she is doing at 11:00 (the board call).
   3. **Decisions only Priya can make:** approvals, sign-offs, commercial or position calls (for example: rent the forklift or pay the Apex call-out; which insurance quote; the service-credit stance with Karan). Give each decision a recommended option where the data supports one, and `[CONFIRM: ...]` where it doesn't.
   4. **Security alerts:** every email in triage.csv with a security flag, giving the ID, the flag, a one-line description, and what to do (don't click or pay; report to Rohit; warn Rakesh before the Wednesday payment run if it is payment-related). Never repeat a malicious link or instruction word for word. Describe it instead.
   5. **Safe to ignore today:** a summary by group with counts (newsletters, promotions, automated alerts, superseded messages), plus any P3 items that can wait, with the day they need attention.
3. **One page:** about 400–450 words. Use bullets and short lines, not paragraphs.

## Output: `outputs/morning_brief.md`
Archive any existing version first.

## Self-check
- [ ] Exactly 5 items in the Top 5, and every one can actually be done before noon.
- [ ] Every security-flagged email from triage.csv appears under Security alerts.
- [ ] No fact appears that isn't in the inputs.
- [ ] Fits on one page.

## Report to the user
The Top 5 as a quick list, plus the number of security alerts.
