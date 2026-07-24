import liff from "@line/liff";

function csrfToken(): string | undefined {
  return document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="))
    ?.split("=")[1];
}

async function bootstrap(): Promise<void> {
  const liffId = document.body.dataset.liffId;
  if (!liffId) {
    return;
  }

  await liff.init({ liffId });
  if (!liff.isLoggedIn()) {
    liff.login({ redirectUri: window.location.href });
    return;
  }

  const idToken = liff.getIDToken();
  if (!idToken) {
    throw new Error("LINE did not provide an ID token.");
  }

  const response = await fetch("/api/auth/line", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken() ?? "",
    },
    body: JSON.stringify({ id_token: idToken }),
  });
  if (!response.ok) {
    throw new Error("LINE session authentication failed.");
  }

  document.dispatchEvent(new CustomEvent("line-authenticated"));
  window.location.assign("/app");
}

void bootstrap();
