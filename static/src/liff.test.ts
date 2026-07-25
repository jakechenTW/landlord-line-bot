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

  it("emits authentication before accepting with the refreshed CSRF token", async () => {
    const client = liffClient(true);
    const events: string[] = [];
    const onAuthenticated = () => events.push("line-authenticated");
    document.addEventListener("line-authenticated", onAuthenticated);
    document.cookie = "csrftoken=old-token";
    const fetcher = vi
      .fn()
      .mockImplementationOnce(async () => {
        document.cookie = "csrftoken=new-token";
        return response(200);
      })
      .mockImplementationOnce(async () => {
        expect(events).toEqual(["line-authenticated"]);
        return response(201);
      });
    const navigate = vi.fn();

    await bootstrap({ liffClient: client, fetcher, navigate });

    expect(fetcher).toHaveBeenNthCalledWith(
      1,
      "/api/auth/line",
      expect.objectContaining({ headers: expect.objectContaining({ "X-CSRFToken": "old-token" }) }),
    );
    expect(fetcher).toHaveBeenNthCalledWith(
      2,
      "/api/leases/invitations/accept",
      expect.objectContaining({
        body: JSON.stringify({ credential: "CaseSensitive-Token" }),
        headers: expect.objectContaining({ "X-CSRFToken": "new-token" }),
      }),
    );
    expect(sessionStorage.getItem(INVITATION_STORAGE_KEY)).toBeNull();
    expect(navigate).toHaveBeenCalledWith("/app");
    document.removeEventListener("line-authenticated", onAuthenticated);
  });

  it("clears a stored credential after a terminal invitation failure", async () => {
    history.replaceState(null, "", `${window.location.origin}/app/login`);
    sessionStorage.setItem(INVITATION_STORAGE_KEY, "CaseSensitive-Token");
    const fetcher = vi.fn().mockResolvedValueOnce(response(200)).mockResolvedValueOnce(response(410));

    await bootstrap({ liffClient: liffClient(true), fetcher, navigate: vi.fn() });

    expect(sessionStorage.getItem(INVITATION_STORAGE_KEY)).toBeNull();
  });

  it("keeps a credential after a generic 403 acceptance failure", async () => {
    history.replaceState(null, "", `${window.location.origin}/app/login`);
    sessionStorage.setItem(INVITATION_STORAGE_KEY, "CaseSensitive-Token");
    const fetcher = vi.fn().mockResolvedValueOnce(response(200)).mockResolvedValueOnce(response(403));

    await expect(bootstrap({ liffClient: liffClient(true), fetcher, navigate: vi.fn() })).rejects.toThrow(
      "Invitation acceptance is temporarily unavailable.",
    );

    expect(sessionStorage.getItem(INVITATION_STORAGE_KEY)).toBe("CaseSensitive-Token");
  });

  it.each([403, 500])(
    "persists a direct fragment credential for retry after logged-in acceptance status %i",
    async (status) => {
      const fetcher = vi.fn().mockResolvedValueOnce(response(200)).mockResolvedValueOnce(response(status));

      await expect(bootstrap({ liffClient: liffClient(true), fetcher, navigate: vi.fn() })).rejects.toThrow(
        "Invitation acceptance is temporarily unavailable.",
      );

      expect(sessionStorage.getItem(INVITATION_STORAGE_KEY)).toBe("CaseSensitive-Token");
    },
  );
});
