<p align="center">
  <img src="https://komarev.com/ghpvc/?username=Ablation-Tool&color=grey" alt="Profile views">
</p>

# Maison Zoe Open Hardware (`maison-zoe-hardware`)

Unified open-hardware engineering portfolio by **Nuclide Research** consolidating assistive biomechanics, gentle-touch upper and lower limb exoskeletons, binocular vision hardware, modular wearable core enclosures, and smart sensing textiles.

## Architecture & Package Layout

```text
packages/
  zoe-gentle-arm/       59 files  | 39/39 tests | Upper-limb gentle-touch exoskeleton CAD & compliance
  zoe-gentle-stride/   102 files  | 20/20 tests | Lower-limb gait mechanics & spinal CPG CAD
  zoe-binocular-eye/    11 files  |  4/4 tests  | Binocular co-learning vision pair & optics
  zoe-jewelry-case/     66 files  | 43/43 tests | 6-piece wearable core capsule & hub CAD
  zoe-smart-textiles/   13 files  |  3/3 tests  | Biomechanical Laplace pressure & SIM socket CAD
```

## Hardware Packages

| Package | Engineering Scope | Verified Suite | Upstream Snapshot |
| :--- | :--- | :---: | :--- |
| [`packages/zoe-gentle-arm`](packages/zoe-gentle-arm) | Pediatric & assistive gentle-touch upper-limb exoskeleton CAD and passive compliance models | `39/39` | `556e9756` (59 files) |
| [`packages/zoe-gentle-stride`](packages/zoe-gentle-stride) | Assistive lower-limb gait mechanics and computational locomotion dynamics | `20/20` | `b3cbb352` (102 files) |
| [`packages/zoe-binocular-eye`](packages/zoe-binocular-eye) | Binocular co-learning vision pair and cross-eye gap-filling optics | `4/4` | `4a565a6c` (11 files) |
| [`packages/zoe-jewelry-case`](packages/zoe-jewelry-case) | Modular 6-piece assistive wearable core capsule and enclosure CAD | `43/43` | `a10e9803` (66 files) |
| [`packages/zoe-smart-textiles`](packages/zoe-smart-textiles) | Biomechanical sensing textiles comfort simulator and 3-tier hardware protocols | `3/3` | `02611c91` (13 files) |

## Quickstart & Verification

```bash
# Run package tests across all 5 hardware kits (109/109 passing)
for pkg in zoe-binocular-eye zoe-gentle-arm zoe-gentle-stride zoe-jewelry-case zoe-smart-textiles; do
  echo "=== $pkg ==="
  (cd "packages/$pkg" && PYTHONDONTWRITEBYTECODE=1 /home/cowboy/security-tools/bin/python3 -m pytest tests -p no:cacheprovider)
done
```

## Research & Safety Boundary

All CAD, biomechanical simulations, and electronics specifications in this repository are computational and preclinical open-hardware research artifacts:
`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`.
