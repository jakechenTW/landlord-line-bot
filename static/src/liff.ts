import liff from "@line/liff";

type LiffClient = {
  init(options: { liffId: string }): Promise<void>;
  isLoggedIn(): boolean;
  login(options: { redirectUri: string }): void;
  getIDToken(): string | null;
};

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

type BootstrapDependencies = {
  liffClient?: LiffClient;
  fetcher?: Fetcher;
  navigate?: (url: string) => void;
};

export const INVITATION_STORAGE_KEY = "liff-invitation-credential";

function csrfToken(): string | undefined {
  const token = document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="))
    ?.split("=")[1];
  return token ? decodeURIComponent(token) : undefined;
}

export function cleanRedirectUri(): string {
  const url = new URL(window.location.href);
  url.search = "";
  url.hash = "";
  return url.toString();
}

export function captureInvitationCredential(): string | null {
  const credential = new URLSearchParams(window.location.hash.slice(1)).get("invite");
  if (credential) {
    sessionStorage.setItem(INVITATION_STORAGE_KEY, credential);
    history.replaceState(null, "", cleanRedirectUri());
  }
  return credential;
}

function invitationHeaders(): Record<string, string> {
  return {
    "Content-Type": "application/json",
    "X-CSRFToken": csrfToken() ?? "",
  };
}

function isTerminalInvitationFailure(response: Response): boolean {
  return response.status === 410;
}

export async function bootstrap({
  liffClient = liff,
  fetcher = fetch,
  navigate = (url) => window.location.assign(url),
}: BootstrapDependencies = {}): Promise<void> {
  const credential = captureInvitationCredential() ?? sessionStorage.getItem(INVITATION_STORAGE_KEY);
  const liffId = document.body.dataset.liffId;
  if (!liffId) {
    return;
  }

  await liffClient.init({ liffId });
  if (!liffClient.isLoggedIn()) {
    if (credential) {
      sessionStorage.setItem(INVITATION_STORAGE_KEY, credential);
    }
    liffClient.login({ redirectUri: cleanRedirectUri() });
    return;
  }

  const idToken = liffClient.getIDToken();
  if (!idToken) {
    throw new Error("LINE did not provide an ID token.");
  }

  const sessionResponse = await fetcher("/api/auth/line", {
    method: "POST",
    credentials: "same-origin",
    headers: invitationHeaders(),
    body: JSON.stringify({ id_token: idToken }),
  });
  if (!sessionResponse.ok) {
    throw new Error("LINE session authentication failed.");
  }

  document.dispatchEvent(new CustomEvent("line-authenticated"));

  if (credential) {
    const acceptanceResponse = await fetcher("/api/leases/invitations/accept", {
      method: "POST",
      credentials: "same-origin",
      headers: invitationHeaders(),
      body: JSON.stringify({ credential }),
    });
    if (acceptanceResponse.ok || isTerminalInvitationFailure(acceptanceResponse)) {
      sessionStorage.removeItem(INVITATION_STORAGE_KEY);
    } else {
      throw new Error("Invitation acceptance is temporarily unavailable.");
    }
  }

  navigate("/app");
}

void bootstrap();
