# Review exported vCards

Export only the intended contacts through **File → Export → Export vCard**.
Verify the selected count: virtualized lists may expose only a fraction of the
contacts in their accessibility tree, and headings can appear as list items.
Keep the original `.vcf` and full `.abbu` backup unchanged.

Run the helper from this skill's directory (Python 3.9+, standard library only):

```sh
python3 scripts/vcard_duplicates.py audit /path/to/current.vcf
python3 scripts/vcard_duplicates.py clean /path/to/current.vcf \
  --name 'Example Person' --output /path/to/review-only.vcf
```

Audit reports names and counts, never telephone numbers, addresses, notes, or
photo data. Do not commit its output or real contact exports to the skill repo.
The helper supports UTF-8 vCard 3.0 exported by Mac Contacts; unsupported encodings
or versions fail rather than being silently converted.

`clean` requires exact `FN` selection. Each requested name must match one card;
ambiguous names fail. It writes only the selected cards to a new file and refuses
to overwrite any existing path. It preserves all original physical lines except
fully duplicated supported fields and their duplicated group metadata. It does
not merge contacts, normalize telephone numbers, change labels, edit IDs, remove
distinct field types, or communicate with iCloud.

Equality is deliberately conservative:

- Ungrouped contact fields must have exactly the same property, parameters, and
  value. Different `TYPE` or `PREF` values remain separate.
- For `itemN` groups, compare the entire group, including labels and address
  metadata, while ignoring the group identifier and ordering of its properties.
  Remove a later group only if the whole group is identical.
- Preserve unknown grouped properties instead of guessing their semantics.
- Preserve notes, images, names, UID, revision, and other scalar properties.

The helper's counts are not Apple's duplicate counts. Apple may compare values
differently. “No exact duplicate fields” does not prove the built-in scan is zero.

## Applying a reviewed copy

Before replacement, verify that the export contains any notes and photos present
on the originals: vCard export settings can omit these. If the export is
incomplete, obtain a complete export or edit the original through Contacts;
do not replace it with a partial copy.

If replacement is appropriate within the user's authorized cleanup, import just
the reviewed cards through Contacts. Choose **Review Duplicates**, confirm the
expected existing contacts match, and compare **Keep Old**, **Keep New**, and
**Update** previews before submitting:

- **Keep New** is intended to retain the cleaned import instead of the original.
  Confirm that unique fields, notes, and photos remain present in the preview.
- **Update** can combine the old fields with the new ones and reintroduce the
  duplicates being removed.
- **Keep Both** creates another card and is unsuitable for this replacement.

Matching by UID or name and retaining the selected replacement must be verified
in the live application. In the originating session this import approach did
**not** produce a zero duplicate-information scan. Do not assume it is reliable,
automatically delete the originals, or repeat it indefinitely.

After one reviewed replacement attempt, scan again and, when necessary, export
the affected cards afresh to verify the actual stored values. If the same result
persists, report the limitation and retain recovery files. A local cleaned file
is an artifact for review, not evidence that iCloud accepted the changes.
