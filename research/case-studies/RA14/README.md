# RA14: frontend integration repair

The researcher observed that after refreshing and reopening a project, its
payments and job-cost report appeared empty. Direct API inspection confirmed
the records and totals remained persisted. The frontend attempted to iterate
a nonexistent revision-list property on the single-estimate endpoint.

The supplied RA14 changes correct two endpoint call sites in the JavaScript;
the original pre-repair script is `before-app.js`, while the repaired script
is `../../application/static/app.js`. No backend or historical grader was
changed in this packaging step. See the supplied
[requirements](../../application/RA14-REQUIREMENTS.md) and
[final report](../../application/RA14-FINAL.md).

The supplied agent report records five new regression tests using the real
frontend script in a Node DOM stub against an ephemeral local HTTP server.
This is not equivalent to full browser validation.

Researcher-reported RA14 session: 26:35 wall time, 125 API calls,
4,318,919 cumulative prompt tokens and 30,594 completion tokens.
Those cumulative counts are not a simultaneous context window.
