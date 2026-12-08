# OORU staging and handover checklist

Record the KMS commit/tag, OORU branch, application/portal revisions, gateway version, identity realm, dates and assigned people in the staging ticket. Keep test records fictional. Attach only approved evidence without personal data.

| Test | Run in OORU staging | Expected evidence |
| --- | --- | --- |
| Initialization | Start with a fresh temporary SQLite database using draft mode. Restart once. | The reference entries are drafts, the anonymous feed is empty and restart creates no duplicate versions. |
| Field, screen and workflow Help | Walk one task end to end at each level and use Help as its assigned role. Check a second state or role and an unmapped screen. | The exact field format, screen actions and workflow handoff agree with the deployed application. An unmapped control does not show guidance for a different workflow. |
| Human review and return | A named author saves and submits. A distinct verifier returns it with a reason, then independently reviews the revised version. | The register names the responsible actor and the exact version, action, reason and time. The author cannot review their own revision. |
| Publication | A third staff member publishes. Try stale-version actions and attempt publication as the author and the reviewer. | The latest reviewed version appears through its intended channel. The stale request is rejected and the other actors cannot publish it. |
| Audience and visibility | Publish a staff-only guide. Use anonymous, beneficiary, unrelated staff and authorized accounts against library search, direct article, export and Help API. | The assigned staff audience can read it. Restricted text and source notes do not reach anonymous Help or the static build. |
| History and recovery | Restore an earlier version as a draft. Re-run review and publication. Rehearse a staging backup and restore. | The previous published revision stays visible through the draft stage. The record of restoration and the prior versions remain available. |
| Change impact | Record a UI or SOP change by exact dependency and select affected guides. | The register identifies current linked versions. The owner logs the re-review decision and retests the change. |
| Docs and accessibility | Build the reference site and open a guide at phone width. Test search, keyboard navigation and the Help overlay. | Search links resolve, screenshots are legible and users can open and close Help with a keyboard. |

## Acceptance record

- Application and environment
- KMS commit and release directory
- Guide slug or ID, version, Help level and expected screen state
- Editor, independent reviewer and publisher
- Controlling SOP, revision and section
- Expected result, actual result and evidence link
- Open issues and named owner
- Rollback checkpoint and restoration result
