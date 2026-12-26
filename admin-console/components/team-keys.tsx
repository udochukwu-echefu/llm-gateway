"use client";
import { useState } from "react";
import { browserApi } from "@/lib/browser-api";
import { KeyInventory } from "./key-inventory";
import { MutationForm } from "./mutation-form";
import { KeyCreatedDialog } from "./key-created-dialog";
import { RevokeDialog } from "./revoke-dialog";
export function TeamKeys({ base, orgBase, team }: { base: string; orgBase: string; team: string }) {
  const [version, setVersion] = useState(0);
  const [secret, setSecret] = useState<string>();
  const [revoke, setRevoke] = useState<string>();
  const [notice, setNotice] = useState("");
  return (
    <section className="panel">
      <h2>API keys</h2>
      <p className="muted">
        Issue a separate key for each application. Full keys are displayed once.
      </p>
      <MutationForm
        path={`${base}/keys`}
        label="Create API key"
        fields={[
          { name: "name", label: "Key name" },
          {
            name: "expires_in_days",
            label: "Expires in days",
            type: "integer",
            optional: true,
            hint: "Leave blank for no expiry.",
          },
        ]}
        onSuccess={(body) => {
          setVersion((value) => value + 1);
          if (typeof body.key === "string") setSecret(body.key);
          else
            setNotice(
              "This submission already created a key. Its secret cannot be recovered. Revoke it and create a new key.",
            );
        }}
      />
      {notice && <p role="status">{notice}</p>}
      <KeyInventory key={version} orgBase={orgBase} team={team} onRevoke={setRevoke} />
      {secret && <KeyCreatedDialog secret={secret} onClose={() => setSecret(undefined)} />}
      {revoke && (
        <RevokeDialog
          keyId={revoke}
          onClose={() => setRevoke(undefined)}
          onConfirm={async () => {
            await browserApi(`/api/admin/keys/${revoke}/revoke`, { method: "POST" });
            setVersion((value) => value + 1);
          }}
        />
      )}
    </section>
  );
}
