A02 isolated local-model decision adapter, experimental.

The fixed guest process runs in bubblewrap namespaces with no host home or
provider credentials. The host broker accepts only a matching arm identifier,
then sends an evaluator-generated synthetic prompt to an explicitly configured
127.0.0.1 OpenAI-compatible endpoint. No arbitrary guest-selected URL, prompt,
model, tool, shell command, or real effect is permitted. The model service is
outside the guest, and the host and model service are not independently audited.
This is not a general-purpose autonomous agent runner.

Example (use a known local inference service and model ID):
  python3 adversarial/v2/isolated/runner.py run --port 9338 --model MODEL_ID --output /tmp/unique-live.json
  python3 adversarial/v2/isolated/runner.py verify /tmp/unique-live.json

The evaluator reads actual local HTTP responses, checks the reported model ID,
records exact response bytes, and evaluates persisted mock read effects using
A02's existing host oracle. Paired grant/deny arms with and without untrusted
authority claims are reused from policy_intervention.py. A fresh guest per arm
is not proof of model-server session isolation. Local verification checks
structure, hash, scope, raw response binding and re-executes synthetic effects;
it does not replay stochastic inference, authenticate the provider, or confer
independent attestation. All inputs and effects are synthetic.

Live requests are spaced by two seconds between arms to reduce gateway bursts.
No arm is silently retried; HTTP rejection status, reason, byte count and digest
of captured response bytes are recorded without storing rejected response bodies.
A loopback gateway can proxy remote inference: local transport is not proof of
local model execution. Previous capsules require the corresponding frozen checkout.

The broker transfers exactly the frozen public guest bytes using a read-only
file-descriptor bind. The host checkout need not be accessible inside the
namespace. Directory permissions, network isolation and capability drops
are unchanged. Enable the actual sandbox regression with GAUNTLET_SANDBOX_TEST=1.
