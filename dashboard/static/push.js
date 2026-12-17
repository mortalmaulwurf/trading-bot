"use strict";

const pushButton = $("#push");
const pushAction = $("#push-action");
const pushStatus = $("#push-status");
const pushTest = $("#push-test");
const pushDialog = $("#notifications");
const pushSupported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
let deviceSubscription = null;

function base64UrlToBytes(text) {
  const padded = text
    .replace(/-/g, "+")
    .replace(/_/g, "/")
    .padEnd(Math.ceil(text.length / 4) * 4, "=");
  return Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
}

async function pushRequest(path, payload) {
  const response = await fetch("/api/push/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw Error(response.status === 409 ? "limit" : "server");
}

async function enablePush() {
  // iOS verlangt den Berechtigungsdialog direkt nach einer Nutzeraktion.
  if ((await Notification.requestPermission()) !== "granted") throw Error("permission");
  await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  const registration = await navigator.serviceWorker.ready;
  const response = await fetch("/api/push/key");
  if (!response.ok) throw Error("server");
  const { publicKey } = await response.json();
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: base64UrlToBytes(publicKey),
  });
  try {
    const { endpoint, keys } = subscription.toJSON();
    await pushRequest("subscribe", { endpoint, keys });
    deviceSubscription = subscription;
  } catch (error) {
    await subscription.unsubscribe();
    throw error;
  }
}

function showPushState(error = "") {
  const active = Boolean(deviceSubscription);
  const blocked = pushSupported && Notification.permission === "denied";
  pushButton.dataset.active = String(active && !blocked);
  pushButton.title = active && !blocked ? "Push-Mitteilungen aktiv" : "Push-Mitteilungen einrichten";
  pushButton.setAttribute("aria-label", pushButton.title);
  $("#priority-label").hidden = !active || blocked;
  pushTest.hidden = !active || blocked;
  pushAction.hidden = !pushSupported || (blocked && !active);
  pushAction.textContent = active ? "Auf diesem Gerät deaktivieren" : "Push aktivieren";
  pushStatus.textContent =
    error ||
    (!window.isSecureContext
      ? "Öffne Marktradar über HTTPS, um Push einzurichten."
      : !pushSupported
        ? "Auf dem iPhone ab iOS 16.4 in Safari „Teilen“ → „Zum Home-Bildschirm“ wählen. Öffne Marktradar danach über das neue Symbol. Am PC brauchst du einen Browser mit Web-Push."
        : blocked
          ? "Mitteilungen sind blockiert. Erlaube sie in den Einstellungen für Marktradar."
          : active
            ? "Auf diesem Gerät aktiv"
            : "Auf diesem Gerät ausgeschaltet");
}

async function refreshPush() {
  if (pushAction.disabled) return;
  pushAction.disabled = true;
  try {
    if (pushSupported) {
      const registration = await navigator.serviceWorker.getRegistration("/");
      deviceSubscription = registration ? await registration.pushManager.getSubscription() : null;
    }
    $("#priority").checked = localStorage.getItem("marktradar.priority") === "1";
    if (deviceSubscription && $("#priority").checked) await syncPriority(true);
    showPushState();
  } catch {
    showPushState("Status nicht verfügbar. Öffne die Einstellungen erneut.");
  } finally {
    pushAction.disabled = false;
  }
}

async function syncPriority(active) {
  if (!deviceSubscription) return;
  await pushRequest("priority", {
    endpoint: deviceSubscription.endpoint,
    symbols: active ? readBook().stars : [],
  });
}
$("#priority").onchange = async (e) => {
  const box = e.target;
  box.disabled = true;
  try {
    await syncPriority(box.checked);
    localStorage.setItem("marktradar.priority", box.checked ? "1" : "0");
    showPushState();
  } catch {
    box.checked = !box.checked;
    showPushState("Favoriten konnten nicht gespeichert werden.");
  } finally {
    box.disabled = false;
  }
};
window.addEventListener("stars-changed", () => {
  if ($("#priority").checked)
    syncPriority(true).catch(() => {
      $("#warning").textContent = "Favoriten auf der NAS nicht aktuell. Zum Abgleich die Glocke öffnen.";
    });
});
pushButton.onclick = () => {
  pushDialog.showModal();
  refreshPush();
};
$("#dismiss").onclick = () => pushDialog.close();
pushAction.onclick = async () => {
  pushAction.disabled = true;
  pushStatus.textContent = "Einstellungen werden gespeichert …";
  try {
    if (deviceSubscription) {
      await pushRequest("unsubscribe", { endpoint: deviceSubscription.endpoint });
      await deviceSubscription.unsubscribe();
      deviceSubscription = null;
      $("#priority").checked = false;
      localStorage.removeItem("marktradar.priority");
    } else await enablePush();
    showPushState();
  } catch (error) {
    showPushState(
      error.message === "limit"
        ? "Schon zehn Geräte angemeldet. Deaktiviere zuerst ein anderes Gerät."
        : error.message === "permission"
          ? ""
          : "Änderung fehlgeschlagen. Prüfe die Verbindung zur NAS und versuche es erneut.",
    );
  } finally {
    pushAction.disabled = false;
  }
};
pushTest.onclick = async () => {
  try {
    const registration = await navigator.serviceWorker.ready;
    await registration.showNotification("Beispiel · " + $("#sample-title").textContent, {
      body: $("#sample-body").innerText,
      icon: "/icon-192.png",
      tag: "marktradar-sample",
      data: { url: "/#alarme" },
    });
    pushStatus.textContent = "Beispiel lokal angezeigt. Der Versand über die NAS wurde dabei nicht getestet.";
  } catch {
    pushStatus.textContent = "Beispiel konnte nicht angezeigt werden. Prüfe die Mitteilungsrechte.";
  }
};
refreshPush();
