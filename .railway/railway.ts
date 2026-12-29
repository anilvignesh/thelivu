import { defineRailway, github, postgres, project, service, volume } from "railway/iac";

// Replaces railway.toml. Pushing this file changes nothing: it only takes effect through `railway config apply`.
// Steps: ops/railway/README.md
export default defineRailway(() => {
  const repo = github("anilvignesh/thelivu", { checkSuites: false });

  const Postgres = postgres("Postgres", { region: "asia-southeast1-eqsg3a" });
  Postgres.networking = { privateNetworkEndpoint: "postgres", tcpProxies: { "5432": {} } };
  const thelivuVolume = volume("thelivu-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "asia-southeast1-eqsg3a", sizeMB: 5000 });
  const postgresVolume = volume("postgres-volume", { alerts: { usage: { "100": {}, "80": {}, "95": {} } }, allowOnlineResize: true, region: "asia-southeast1-eqsg3a", sizeMB: 5000 });
  const thelivu = service("thelivu", {
    source: repo,
    build: { builder: "NIXPACKS" },
    deploy: { startCommand: "python run.py", restartPolicyType: "ALWAYS" },
    replicas: { "asia-southeast1-eqsg3a": 1 },
    volumeMounts: { "/data": thelivuVolume },
  });
  const thelivuAgent = service("thelivu-agent", {
    source: repo,
    build: { builder: "NIXPACKS" },
    deploy: { startCommand: "python run.py", restartPolicyType: "ALWAYS" },
    replicas: { "asia-southeast1-eqsg3a": 1 },
  });

  return project("brave-determination", {
    // Variables stay owned by Railway. Without this, any variable set in Railway but not listed here is planned for deletion.
    variables: { managed: false },
    resources: [Postgres, thelivu, thelivuAgent, thelivuVolume, postgresVolume],
  });
});
