"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { RoleGuard } from "@/components/RoleGuard";
import { ApiClientError, getApiClient } from "@/lib/api/client";
import type { SmsSimulationRecord } from "@/lib/api/types";

export default function SmsSimulatorPage() {
  const [phone, setPhone] = useState("+919876543210");
  const [command, setCommand] = useState("ENDORSE W01-A 2");
  const [log, setLog] = useState<SmsSimulationRecord[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getApiClient()
      .listSmsLog()
      .then((items) => {
        if (active) setLog(items);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const record = await getApiClient().simulateSmsCommand(phone, command);
      setLog((prev) => [record, ...prev]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "SMS simulation failed.");
    }
  }

  return (
    <RoleGuard allowedRoles={["resident", "municipal", "analyst", "youth_council"]}>
      <AppShell
        title="Offline SMS / IVR Simulator"
        subtitle="Demonstrates offline endorsement and issue reporting without a smartphone."
      >
        <div className="mb-5 rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs font-semibold text-amber-900">
          Simulated Gateway — No real telecom integration is claimed. All messages are logged to
          the prototype SMS simulator.
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <form
            onSubmit={handleSubmit}
            className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-5 space-y-4 h-fit"
          >
            <h2 className="text-base font-bold text-[var(--foreground)]">Send Simulated SMS</h2>

            <div>
              <label htmlFor="sms-phone" className="block text-xs font-medium text-[var(--civic-slate-600)]">
                Resident phone (masked in log)
              </label>
              <input
                id="sms-phone"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label htmlFor="sms-command" className="block text-xs font-medium text-[var(--civic-slate-600)]">
                SMS Command
              </label>
              <input
                id="sms-command"
                value={command}
                onChange={(e) => setCommand(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--civic-slate-200)] px-3 py-2 text-sm font-mono"
              />
            </div>

            <div className="flex flex-wrap gap-2">
              {["ENDORSE W01-A 2", "REPORT W01 drain blocked", "STATUS"].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setCommand(preset)}
                  className="rounded border border-[var(--civic-slate-200)] px-2.5 py-1 text-xs hover:bg-[var(--civic-green-50)]"
                >
                  {preset}
                </button>
              ))}
            </div>

            {error && (
              <p role="alert" className="text-xs text-red-700">
                {error}
              </p>
            )}

            <button
              type="submit"
              className="w-full rounded-lg bg-[var(--civic-green-600)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--civic-green-700)]"
            >
              Simulate SMS
            </button>
          </form>

          <section className="rounded-xl border border-[var(--civic-slate-200)] bg-white p-5">
            <h2 className="text-base font-bold text-[var(--foreground)]">Simulated SMS Log</h2>
            {log.length === 0 ? (
              <p className="mt-3 text-xs text-[var(--civic-slate-600)]">
                No simulated SMS messages sent yet.
              </p>
            ) : (
              <div className="mt-3 space-y-2.5" data-testid="sms-log">
                {log.map((item) => (
                  <article
                    key={item.id}
                    className="rounded-lg border border-[var(--civic-slate-200)] bg-[var(--civic-green-50)]/40 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold">{item.phoneMasked}</span>
                      <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                        Simulated
                      </span>
                    </div>
                    <p className="mt-1 font-mono text-[var(--foreground)]">&gt; {item.command}</p>
                    <p className="mt-1 text-[var(--civic-green-800)]">{item.reply}</p>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      </AppShell>
    </RoleGuard>
  );
}
