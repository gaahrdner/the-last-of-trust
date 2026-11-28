#!/usr/bin/env bash
# Attack Scenario 04: Live Firmware Swap / Rollback via Redfish UpdateService.SimpleUpdate
# Demonstrates real UEFI ROM replacement -> PCR 0 / PCR 7 boot drift -> attestation failure & workload revocation.
set -euo pipefail

HOST_URL="${HOST_URL:-http://127.0.0.1:8081}"
VERIFIER_URL="${VERIFIER_URL:-http://127.0.0.1:8888}"
BMC_URL="${BMC_URL:-https://127.0.0.1:8443}"
BMC_AUTH="${BMC_AUTH:-root:0penBmc}"

echo "[1/5] Enrolling current firmware baseline..."
curl -sf -X POST "${VERIFIER_URL}/api/v1/enroll" >/dev/null
BEFORE=$(curl -sf -X POST "${VERIFIER_URL}/api/v1/attest")
CUR_PROFILE=$(curl -skf -u "$BMC_AUTH" "${BMC_URL}/redfish/v1/UpdateService/FirmwareInventory/host-firmware" | jq -r '.Oem.TheLastOfTrust.profile // "standard"')
NEXT_PROFILE=$([ "$CUR_PROFILE" = "standard" ] && echo "secboot" || echo "standard")
echo "      Current profile=${CUR_PROFILE}, PCR 0=$(echo "$BEFORE" | jq -r '.pcrs["0"][0:20]')..., verdict=$(echo "$BEFORE" | jq -r '.verdict')"

echo "[2/5] Swapping UEFI firmware ROM (${CUR_PROFILE} -> ${NEXT_PROFILE}) via Redfish UpdateService.SimpleUpdate..."
curl -skf -u "$BMC_AUTH" -X POST -H 'Content-Type: application/json' \
    -d "{\"ImageURI\":\"firmware://${NEXT_PROFILE}\"}" \
    "${BMC_URL}/redfish/v1/UpdateService/Actions/UpdateService.SimpleUpdate" | jq '{status, profile, message}'

echo "[3/5] Waiting for host to cold-reboot with new UEFI firmware ROM..."
sleep 6
for i in $(seq 1 60); do
    if curl -sf "${HOST_URL}/health" >/dev/null 2>&1; then
        NEW_PROFILE=$(curl -skf -u "$BMC_AUTH" "${BMC_URL}/redfish/v1/UpdateService/FirmwareInventory/host-firmware" | jq -r '.Oem.TheLastOfTrust.profile')
        if [ "$NEW_PROFILE" = "$NEXT_PROFILE" ]; then
            echo "      Host booted with profile=${NEW_PROFILE} (secure_boot=$(curl -sf "${HOST_URL}/health" | jq -r '.secure_boot'))"
            sleep 3
            break
        fi
    fi
    if [ "$i" -eq 60 ]; then
        echo "Timed out waiting for host reboot after firmware swap" >&2
        exit 1
    fi
    sleep 3
done

echo "[4/5] Running remote attestation against original baseline (expecting boot PCR drift)..."
HTTP_CODE=$(curl -s -o /tmp/tlot_fwswap.json -w "%{http_code}" -X POST "${VERIFIER_URL}/api/v1/attest")
jq '{verdict, boot_pcr_mismatches: [.boot_pcr_mismatches[] | {pcr, description}], eventlog_changed: .eventlog.changed_from_baseline}' /tmp/tlot_fwswap.json
BOOT_DRIFTS=$(jq '.boot_pcr_mismatches | length' /tmp/tlot_fwswap.json)
rm -f /tmp/tlot_fwswap.json

[ "$HTTP_CODE" = "409" ] && [ "$BOOT_DRIFTS" -gt 0 ] || {
    echo "Expected HTTP 409 with boot PCR drift, got HTTP ${HTTP_CODE} (drifts=${BOOT_DRIFTS})" >&2
    exit 1
}

echo "[5/5] Verifying protected workload access is revoked..."
WL_CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "${VERIFIER_URL}/api/v1/demo/workload")
[ "$WL_CODE" = "403" ] || { echo "Expected HTTP 403 workload revocation, got ${WL_CODE}" >&2; exit 1; }
echo "[OK] Attack 04 detected real firmware swap (${CUR_PROFILE} -> ${NEXT_PROFILE}): ${BOOT_DRIFTS} boot PCR(s) drifted, workload revoked (HTTP 403)"
