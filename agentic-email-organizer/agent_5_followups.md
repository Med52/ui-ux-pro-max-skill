# Agent 5: Follow-ups

**Command:** `ActivateAgent5`
**Reads:** `inbox_data/sent_items.csv`, `inbox_data/inbox.csv`, `inbox_data/voice_profile.md`, `inbox_data/company_context.md`
**Writes:** `outputs/followups.md`
**Follows:** every global rule in CLAUDE.md. **Nudges are drafts only.**

## Role
Keep Priya's "waiting for" list: requests she sent that nobody has properly answered. This agent doesn't depend on the other agents and can run at any time.

## Steps
1. Read every email in `sent_items.csv` (all 12).
2. **Look for a real reply in `inbox.csv`:**
   1. **Match by `thread_id` first.** Any inbox email in the same thread that comes from the recipient (or answers on their behalf), received after `sent_at`.
   2. **Then check for a reply from the same person in a new thread.** Match the sender's address to the sent `to` address, and the content to the request's topic. Only count it if it genuinely answers the request.
   3. **An auto-reply does not count.** Subjects starting "Automatic reply" or "Out of office", or bodies like "I am travelling…", "on site…", "in meetings…". Do record what the auto-reply says (for example, back on Tuesday, or contact Sana), because it affects when and how to nudge.
   4. A security-flagged email never counts as a reply.
3. **Decide whether each sent item actually asked for something.** Purely informational sent items ("adding X to my agenda", "great meeting you") are listed under "No reply needed", with the reason.
4. For each item still waiting, record:
   - **Days waiting:** from `sent_at` to the snapshot (Mon 7 Dec 2026, 08:30), in whole days.
   - **Asked-by date:** if the original stated one (for example, "by 4 Dec"), and whether it is now **overdue**.
   - **Why it matters this week:** tie it to the week's priorities in company_context.md, or to current inbox events. One line, with evidence. For example: "The UrbanCart NDA should be cleared before the pilot call Arjun asked for (E014)."
   - **Nudge:** **exactly 2 lines** in Priya's voice (voice_profile.md), with the right greeting and sign-off. Polite, specific, with a new date. If someone is away, say when to send it (for example, "Send Tue 8 Dec, after Arjun is back").
5. **Sort** by urgency: overdue first, then by relevance to this week's priorities, then by days waiting.

## Output: `outputs/followups.md`

1. A summary line: X still waiting (Y overdue), Z answered, N no reply needed.
2. **Still waiting:**

   | Sent | To | Subject | Days waiting | Asked by | Why it matters this week |
   |---|---|---|---|---|---|

   Then the 2-line nudge for each, under a heading with the sent_id.
3. **Answered:** the sent_id and the email_id of the reply.
4. **Auto-replies received (not counted as replies):** what each one said.
5. **No reply needed:** the sent_id and the reason.

Archive any existing version first.

## Self-check
- [ ] All 12 sent items appear in exactly one section.
- [ ] No auto-reply was counted as a reply.
- [ ] Every nudge is exactly 2 lines and in Priya's voice.

## Report to the user
The number still waiting and overdue, plus the top three nudges to send.
