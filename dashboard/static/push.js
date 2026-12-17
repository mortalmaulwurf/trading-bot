"use strict";

// Schalter für Web-Push. Auf dem iPhone funktioniert das nur über das Symbol auf dem Home-Bildschirm.
const pushButton = document.getElementById("push");

const pushSupported =
  "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

function base64UrlToBytes(text) {
  const padded = text.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(text.length / 4) * 4, "=");
  return Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
}

async function existingSubscription() {
  const registration = await navigator.serviceWorker.getRegistration("/");
  return registration ? registration.pushManager.getSubscription() : null;
}

async function enablePush() {
  if ((await Notification.requestPermission()) !== "granted") throw Error("denied");
  const registration = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  await navigator.serviceWorker.ready;
  const { publicKey } = await (await fetch("/api/push/key")).json();
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: base64UrlToBytes(publicKey),
  });
  const { endpoint, keys } = subscription.toJSON();
  const response = await fetch("/api/push/subscribe", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ endpoint, keys }),
  });
  if (!response.ok) throw Error("subscribe");
}

async function disablePush(subscription) {
  await fetch("/api/push/unsubscribe", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ endpoint: subscription.endpoint }),
  });
  await subscription.unsubscribe();
}

async function refreshPushButton() {
  if (!pushButton) return;
  if (!pushSupported) {
    pushButton.hidden = false;
    pushButton.disabled = true;
    pushButton.textContent = "Push: zuerst zum Home-Bildschirm hinzufügen";
    return;
  }
  const subscription = await existingSubscription();
  pushButton.hidden = false;
  pushButton.disabled = false;
  pushButton.textContent = subscription ? "Benachrichtigungen aus" : "Benachrichtigungen an";
  pushButton.dataset.active = subscription ? "true" : "false";
}

if (pushButton && pushSupported) {
  pushButton.addEventListener("click", async () => {
    pushButton.disabled = true;
    try {
      const subscription = await existingSubscription();
      if (subscription) await disablePush(subscription);
      else await enablePush();
    } catch {
      pushButton.textContent = "Fehlgeschlagen, erneut versuchen";
      return;
    } finally {
      pushButton.disabled = false;
    }
    refreshPushButton();
  });
}
refreshPushButton();
