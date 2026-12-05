import type { Role } from "./types";

export const DEMO_PASSWORD = "demo1234";

export interface DemoUser {
  email: string;
  name: string;
  role: Role;
  does: string;
}

export interface DemoOrg {
  slug: string;
  name: string;
  blurb: string;
  users: DemoUser[];
}

const ROLE_DOES: Record<Role, string> = {
  analyst: "Runs the agent on today's feed and reviews the proposed plan.",
  approver: "Approves or rejects each deployment. Only an approval runs deploy_patch.",
  auditor: "Read-only: tool-call log, decisions, what the model saw.",
};

const users = (domain: string, names: [string, string, string]): DemoUser[] =>
  (["analyst", "approver", "auditor"] as const).map((role, i) => ({
    email: `${role}@${domain}`,
    name: names[i],
    role,
    does: ROLE_DOES[role],
  }));

export const DEMO_ORGS: DemoOrg[] = [
  {
    slug: "harborview",
    name: "Harborview Dental Group",
    blurb: "14 endpoints: clinic PCs, an imaging workstation, RD Gateway and web server.",
    users: users("harborview.example", ["Dana Ortiz", "Sam Whitfield", "Priya Raman"]),
  },
  {
    slug: "kestrel",
    name: "Kestrel Freight",
    blurb: "10 endpoints, warehouse PCs and servers, with a peak-season change freeze.",
    users: users("kestrel.example", ["Marek Novak", "Lena Brooks", "Tom Adeyemi"]),
  },
];
