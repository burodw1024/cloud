# BURO access policies

Open **User Access → Access dashboard**. Authorized staff can inspect assignments. Only an active superuser can create templates or apply a CSV or form preview.

1. Choose **Individual user** for a single exception, **Django group** for a role, **Organization attributes** to intersect fields from the latest applied roster, or **Default** for accounts without either an explicit loan or tool policy. The default includes users who currently inherit tools from groups. The builder excludes staff, superusers and inactive accounts. A batch must contain 1–100 eligible accounts.
2. Choose **Allow selected tools only** or **Deny all query tools**. Search by module, display name or tool name. The list excludes disabled modules, disabled tools and outbound delivery tools. An explicit selection replaces inherited tool eligibility. Server-side operation restrictions still apply.
3. For UI tools, choose division, zone, area or branch and select one or more locations. A division here means the geographic branch directory. The division in audience filters means the employee roster. Review the expanded list of active branches, especially if the directory is incomplete. Other tool modes require no UI branches and depend on their own authorization. The builder rejects mixed UI and non-UI tool grants.
4. Enter the approval reference. **Preview policy** shows the current and proposed assignments. Review all names and codes. Confirm within ten minutes. Reopen User access for the audit history. A stale preview requires another review.
5. To reuse settings without applying them, enter a descriptive name in the reason field and use **Save template only**. The last 20 saved templates are available from the audit history dropdown. Loading a template resets the audience to individual with no account selected. Enter a new approval reason before applying.

## Boundaries and precedence

These are snapshot assignments using role and attribute filters. They do not add Django permissions or automatically track transfers, new branches or group membership. Reconcile against current personnel records after transfers and departures. Removing a member from a Django group does not revoke an explicit selection. Use the individual deny option to block query tools. Removing an explicit policy altogether restores inherited access.

Defaults always skip existing individual policies. Group and roster batches skip them unless you select the override checkbox. Each approved replacement clears previous zone grants and replaces both tool and branch selections. The earliest existing expiry remains in force. Review expired grants separately. Two successive approved overrides do not combine. The latest replacement controls.

Use synthetic staging accounts first. Verify a permitted and an excluded branch at the report endpoint. Also test exports and scheduled delivery separately. An empty loan scope does not restrict independent services. No migration is required. Include static/agentic_ai/policy_builder.js in the normal static asset deployment.
