import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@line/liff", () => ({
  default: {},
}));

import {
  INVITATION_STORAGE_KEY,
  bootstrap,
  captureInvitationCredential,
  cleanRedirectUri,
} from "./liff";

const response = (status: number): Response => new Response(null, { status });

const liffClient = (loggedIn: boolean) => ({
  init: vi.fn().mockResolvedValue(undefined),
  isLoggedIn: vi.fn().mockReturnValue(loggedIn),
  login: vi.fn(),
  getIDToken: vi.fn().mockReturnValue("id-token"),
});

beforeEach(() => {
  document.body.dataset.liffId = "liff-id";
  sessionStorage.clear();
  history.replaceState(
    null,
    "",
    `${window.location.origin}/app/login?tracking=1#invite=CaseSensitive-Token`,
  );
});

describe("LIFF invitation bootstrap", () => {
  it("captures a fragment credential and immediately leaves a clean URL", () => {
    expect(captureInvitationCredential()).toBe("CaseSensitive-Token");
    expect(window.location.href).toBe(`${window.location.origin}/app/login`);
    expect(cleanRedirectUri()).toBe(`${window.location.origin}/app/login`);
  });

  it("stores the credential only across an external LIFF login and uses a clean redirect URI", async () => {
    const client = liffClient(false);
    const fetcher = vi.fn();

    await bootstrap({ liffClient: client, fetcher, navigate: vi.fn() });

    expect(sessionStorage.getItem(INVITATION_STORAGE_KEY)).toBe("CaseSensitive-Token");
    expect(client.login).toHaveBeenCalledWith({ redirectUri: `${window.location.origin}/app/login` });
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("posts the case-sensitive credential after session authentication and clears it on success", async () => {
    const client = liffClient(true);
    const fetcher = vi.fn().mockResolvedValueOnce(response(200)).mockResolvedValueOnce(response(201));
    const navigate = vi.fn();

    await bootstrap({ liffClient: client, fetcher, navigate });

    expect(fetcher).toHaveBeenNthCalledWith(
      2,
      "/api/leases/invitations/accept",
      expect.objectContaining({ body: JSON.stringify({ credential: "CaseSensitive-Token" }) }),
    );
    expect(sessionStorage.getItem(INVITATION_STORAGE_KEY)).toBeNull();
    expect(navigate).toHaveBeenCalledWith("/app");
  });

  it("clears a stored credential after a terminal invitation failure", async () => {
    history.replaceState(null, "", `${window.location.origin}/app/login`);
    sessionStorage.setItem(INVITATION_STORAGE_KEY, "CaseSensitive-Token");
    const fetcher = vi.fn().mockResolvedValueOnce(response(200)).mockResolvedValueOnce(response(410));

    await bootstrap({ liffClient: liffClient(true), fetcher, navigate: vi.fn() });

    expect(sessionStorage.getItem(INVITATION_STORAGE_KEY)).toBeNull();
  });
});
