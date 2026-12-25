# 05 backlog-sort: eval

## Checks

1. **Claude-runs. None is missing:** a script takes the entries of the old file by their first words and finds each in the list or in the new file, once.
2. **Claude-runs. A second reader,** fresh, judges 20 entries drawn at random (at least five of them "delete" and five "gone") from the old file alone. Where the two differ on fix or delete, both reasons go to the coordinator; more than four such means the whole class is read again.
3. **Claude-runs.** Each "gone" names a commit, ticket or place in the code that is there.
4. **User-checks.** The user says yes to the deletions, or names the ones that stay.
5. **Claude-runs.** After the rewrite nothing the user kept is missing, and no line names a private project, account, machine or person.

## Done when

1 to 5.
