---
name: icloud-contacts-cleanup
description: Inspect and merge duplicate iCloud contacts through Apple Contacts on Mac, with a full backup, repeat scans, and conservative analysis of exported vCards. Use for requests such as “检查 iCloud 重复联系人”, “合并通讯录”, or “clean up duplicate Apple contacts”.
---

# iCloud contacts cleanup

Manage duplicate contacts while preserving distinct information. An inspection
request authorizes inspection; merging requires the user's instruction to act.
Carry existing authorization forward rather than asking again for the same action.

## Access and scope

Prefer a connected contact tool when its capabilities cover the task. Otherwise
use the available desktop automation tool for Mac Contacts. Read its current
instructions and UI state; do not assume fixed element indices or coordinates.
If neither interface is available, ask for a locally exported vCard to analyze.
Do not silently switch to AppleScript, direct database edits, or credential-based
CardDAV access. This workflow does not require an Apple password.

Confirm the enabled accounts in Contacts settings and the selected list before
scanning. A scan of All Contacts can cover multiple accounts. Describe results as
the Mac's current synchronized copy unless iCloud.com or another device has also
been checked; an enabled account alone does not prove synchronization is complete.

## Inspect, back up, merge

1. Run **Card → Look for Duplicates** and record the exact counts and wording.
   Duplicate cards, duplicated fields, and distinct people are different counts.
   Cancel the dialog for an inspection-only request. Sample matching cards by
   comparing phone, email, organization, and other identifying information.
2. Before the first mutation, export **File → Export → Contacts Archive** to a
   user-owned local folder with a dated, unique filename. Verify that the `.abbu`
   exists and is nonempty. Keep it outside source repositories and note vaults.
3. For an ordinary cleanup, first leave **also merge cards with the same name but
   different information** unchecked when that option is offered. Same name alone
   does not establish identity. If the user subsequently authorizes merging that
   category, proceed without repeating the same confirmation.
4. Re-read the current dialog immediately before clicking Merge. Wording and
   available options can change between scans. If the only action combines an
   unapproved category with approved duplicates, cancel and explain the concrete
   distinction. Do not treat a missing checkbox as an exclusion.
5. Wait for the merge operation to finish, then scan again. A timeout or attempted
   click is not proof of completion. Inspect fresh UI state before retrying a
   mutation whose outcome is uncertain.

The system may retain separate fields for the same number with labels such as
`mobile` and `手机`. Different formatting, labels, or field types need not indicate
different people. Conversely, keep genuinely different numbers and addresses.

## Verification and stopping

Record each scan in a compact table: duplicate cards, duplicated information,
action, result. Do not subtract scan counts to claim a number of deleted people
or cards; the categories and scan wording can change after a merge.

If the UI offers to merge duplicated information **within each card**, that is a
different operation from merging people. It can be within the existing cleanup
scope. Re-scan after a meaningful change, but stop automatic retries when the same
nonzero result repeats without progress. Investigate the exported data instead.
If another method also fails, report the unresolved state rather than entering
an import/merge loop. A changing count is not proof of a sync fault; separate
observations from hypotheses.

Claim completion only at the level verified: for example, “no duplicate cards
reported; two cards still contain duplicated information”. Preserve backups and
exports, report their paths, and distinguish Mac results from cloud/device sync.
Do not delete or re-create entire contacts merely to obtain a zero scan result.

## Local vCard investigation

Read [references/vcard-review.md](references/vcard-review.md) only when built-in
merging stalls or a field-level audit is needed. It covers the bundled read-only
audit and generation of review copies. The script never modifies live contacts.

For the measured outcomes and unresolved import attempt from the originating
session, read [references/session-2026-12-17.md](references/session-2026-12-17.md).
Treat it as evidence about one session, not a guarantee about other macOS versions.

## Apple references

- [Export or archive contacts](https://support.apple.com/guide/contacts/adrbdcfd32e6/mac)
- [Merge contact cards](https://support.apple.com/guide/contacts/adrbk1456/mac)
- [Review duplicates during import](https://support.apple.com/guide/contacts/adrbk1498/mac)

Use current UI observations and check current Apple documentation when menu
behavior differs. Report the actual interface used: desktop UI, connector, or
API. Do not describe local Python file processing as an Apple API call.
