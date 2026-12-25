import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

export const CountdownTimer: React.FC<{ expiresAt: string }> = ({ expiresAt }) => {
  const { t } = useTranslation();
  const [remainingMs, setRemainingMs] = useState(() => new Date(expiresAt).getTime() - Date.now());

  useEffect(() => {
    const tick = () => setRemainingMs(new Date(expiresAt).getTime() - Date.now());
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt]);

  if (remainingMs <= 0) {
    return <span className="text-xs font-medium text-danger">{t("reservations.expiredLabel")}</span>;
  }

  const totalSeconds = Math.floor(remainingMs / 1000);
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  const urgent = totalSeconds < 120;

  return (
    <span
      className={`font-mono text-xs font-semibold ${urgent ? "text-warning" : "text-text-secondary"}`}
    >
      {String(mins).padStart(2, "0")}:{String(secs).padStart(2, "0")}
    </span>
  );
};
