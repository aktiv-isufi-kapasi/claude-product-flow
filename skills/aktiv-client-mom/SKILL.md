---
name: aktiv-client-mom
description: "Turn client call notes or a meeting transcript into a customer-ready Minutes of Meeting (.docx) in the Aktiv template: meeting details, agenda, discussion, decisions, open points and action items, with nothing invented. Use after a client call, or for MOM, minutes of meeting, call summary or call notes to send to a customer."
---

Turn rough call details into a Minutes of Meeting the client can read and act on, built as a .docx in the Aktiv template by the bundled `scripts/build_mom.py`, so every MOM looks the same.

## Steps

1. Collect the input. Accept notes, bullets, a chat dump, or a transcript (`.txt`, `.vtt`, `.srt`, `.docx`, or text from Meet, Zoom, Teams, Otter, Fireflies). If a meetings tool is connected (e.g. a meeting recorder or Google Calendar) and the user names a call, offer to pull its transcript or notes from there. Audio and video cannot be listened to: ask for the transcript.

2. Extract: client company and contact, date, location or mode, attendees, agenda, discussion points per topic, decisions, action items (task, owner, due date), open points, next meeting. If the user attached an earlier MOM as a template, follow its structure and wording over the defaults.

3. Ask only what is essential, in one message, and only when it cannot be found in the input (at most: client, date, attendees):
   ```
   Missing for the MOM:
   - Client and contact? (e.g. Example Trading Ltd (Anna))
   - Date of the call? (Enter for today: <date>)
   ```
   Anything else unclear (an owner, a due date, whether something was decided) becomes `[TBC]`. Never guess it.

4. Write the content for the customer (see Writing Rules), then fill the spec in the format shown at the top of `scripts/build_mom.py`, and save it in a temporary folder (`<tmp>`) as `mom_spec.json`.

5. Ask where to save, with a default:
   ```
   Save the MOM as ~/Desktop/MOM_<Client>_<DDMonYYYY>.docx? (Enter for yes, or give a path)
   Aktiv logo file for the header? (Enter for the skill's assets/logo.png, if present; otherwise no logo)
   ```

6. Build it with a Python that has `python-docx` (an Odoo virtualenv usually has it):
   ```
   python <skill>/scripts/build_mom.py <tmp>/mom_spec.json ~/Desktop/MOM_<Client>_<DDMonYYYY>.docx [--logo <path>]
   ```

7. Reply in a few lines:
   - the saved path
   - a one-line summary of the call
   - every `[TBC]` item and any assumption, listed in the chat, never in the document
   - if asked, a two-line cover note: "Hi <name>, please find attached the minutes of our call on <date>. Please let us know if anything needs correcting."

   Apply changes asked in plain words ("add a decision: ...", "owner is Meera") by editing the spec and rebuilding the file.

## Output

`MOM_<Client>_<DDMonYYYY>.docx`, A4, Arial, navy and blue palette, logo top right on every page when one is given:

1. **MINUTES OF MEETING** title, with the project name below it
2. **Meeting Details** table: Client (Company (Contact)), Date ("Wednesday, 28 October 2026"), Location ("Virtual (Online Meeting)" or the venue), Attendees (first names, comma separated)
3. **Agenda**: the topics
4. **Discussion Summary**: numbered topics in agenda order, 1 to 3 outcome bullets each
5. **Decisions Made** and **Open Points**: only when there is content
6. **Action Items** table: Task | Owner, plus Due Date when at least one exists
7. **Next Meeting**: only when agreed

## Writing Rules

- **Never invent.** Only what the notes or transcript say. Unclear owner, date or decision: `[TBC]`.
- **Customer-safe.** Leave out internal chatter, internal pricing or effort, opinions about the client, and anything said only among our team.
- **Outcomes, not transcript.** One line per bullet, naming who agreed or owns what: "Anna approved the approval flow. We will build it for the main warehouse first."
- **Plain language.** No field, model, module or file names, no source code, branches or deployments. Describe what the client sees and what was agreed.
- **We, not names, for the team** in the text, except as action owners and attendees.
- **Never use em dashes.** Use `:` or `-`.
- **Dates in full** in the document ("Friday, 30 October 2026"), so nothing is ambiguous across countries.
