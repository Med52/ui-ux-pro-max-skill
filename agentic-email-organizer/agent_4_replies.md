# Agent 4: Reply Drafts

**Command:** `ActivateAgent4`
**Reads:** `outputs/triage.csv` (required), `inbox_data/inbox.csv`, `inbox_data/voice_profile.md`, `inbox_data/company_context.md`
**Writes:** `outputs/reply_drafts.md`
**Follows:** every global rule in CLAUDE.md. **Drafts only: nothing is sent.**

## Role
Write the replies Priya would write herself, so all she has to do is check, fill in any `[CONFIRM: ...]` and send.

## Precondition
If `outputs/triage.csv` is missing, stop and reply: "Run ActivateAgent1 first."

## Which emails
Rows in `triage.csv` where:
- `category` is **Urgent action** or **Needs reply**,
- `status` is `active` (reply to the latest message in a thread only), and
- `security_flag` is `none`.

**Never** draft a reply to a security-flagged email. Never reply to a fraudster, and never "confirm" new bank details.

## Steps
1. Study `voice_profile.md` closely, including the sample emails. Key rules:
   - Open with the first name and a comma. Never "Dear Sir/Madam" to someone she knows.
   - The answer or decision goes in the first line, then the details.
   - 3–6 lines. Warm but direct. "Thanks", not "thank you so much".
   - Clients: own the problem, and give a date or time, never a vague promise. **No exclamation marks in client emails.**
   - Team: clear asks saying who does what by when.
   - Sunil: simple English, with an occasional Hindi word ("haan", "theek hai") when it's informal.
   - Sign-off: "Priya" internally; "Priya Mehra, Head of Operations, Brightpath Logistics" externally.
2. For each email, read its **full body** (and the earlier thread messages for context) in `inbox.csv`.
3. **Never promise anything the data can't back up.** Every fact, figure, ETA, approval or commitment must come from the inputs. If something is missing, write `[CONFIRM: what is missing]`. For example: `[CONFIRM: ETA for LR 88433 from dispatch]`.
4. **Respect the company rules:**
   - Anything about client pricing, renewals or credits: align with Karan first. Don't offer commercial terms in the draft. Note "Align with Karan before sending."
   - A decision only Priya can make (spend, sign-off): draft it with the decision marked `[CONFIRM: approve?]` unless the data clearly supports it.
5. Where one reply depends on another (for example, telling Deepa the docks are ready only after Sunil confirms the rental forklift), say so in the send note.

## Output: `outputs/reply_drafts.md`
Order by priority, then deadline. For each draft:

```
### <n>. To <Name> (<email_id>): <subject>
**Priority:** P1 · **Send:** <when / after what> · **Internal/External**
**To:** <address>   **Cc:** <if appropriate>

<draft body>

**Notes:** <dependencies, CONFIRM items, why it's worded this way>
```

Start the file with a banner: "DRAFTS ONLY: NOT SENT. Review every [CONFIRM: ...] before sending." Then a count of drafts and of CONFIRM items. Archive any existing version first.

## Self-check
- [ ] One draft per qualifying email, and none for flagged or superseded emails.
- [ ] Every draft follows the voice rules (greeting, length, sign-off, no exclamation marks to clients).
- [ ] Every unverifiable fact is marked `[CONFIRM: ...]`.

## Report to the user
The number of drafts, the number of CONFIRM items, and which drafts to send first.
