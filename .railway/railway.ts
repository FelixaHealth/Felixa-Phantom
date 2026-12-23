// Railway settings for this repository. Railway does not read this file during a deploy:
// after changing it, run `railway config plan`, read the plan, then `railway config apply`
// (needs `npm install railway`). Variables are not managed here and are never read or written.
import { defineRailway, github, project, service } from "railway/iac";

export const partial = "Felixa-Phantom";

export default defineRailway(() => {
  const phantom = service("Felixa-Phantom", {
    source: github("FelixaHealth/Felixa-Phantom", { branch: "main", checkSuites: false }),
    build: { buildEnvironment: "V3", builder: "DOCKERFILE", dockerfilePath: "Dockerfile" },
    healthcheck: "/health",
    healthcheckTimeout: 300,
    deploy: { restartPolicyType: "ON_FAILURE", restartPolicyMaxRetries: 3 },
    replicas: { "europe-west4-drams3a": 1 },
    networking: { privateNetworkEndpoint: "felixa-phantom" },
  });

  return project("Phantom", { variables: { managed: false }, resources: [phantom] });
});
