# landlord-line-bot
A LINE bot that streamlines rental management for landlords by automating rent reminders and tenant communication.

## LIFF security scope

The browser bootstrap intentionally uses only `liff.init`, `liff.isLoggedIn`,
`liff.login`, and `liff.getIDToken`. Its CSP allows the pinned SDK's
translation and UTS telemetry transports, while continuing to prohibit
`unsafe-eval` and cross-origin form submissions.

The pinned UTS 4.1.0 runtime sends telemetry with `navigator.sendBeacon` or
`fetch`, so its endpoint is limited to `connect-src`. Its image transport is
an Internet Explorer fallback; this ES2022 bundle does not support IE, so that
endpoint is intentionally not added to `img-src`.

LIFF subwindow APIs are intentionally unsupported. Although their
implementation is present in the upstream bundle, this app does not call them,
and the CSP does not allow their `about:blank` evaluation or message-handler
form flow.
