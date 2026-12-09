"""Reach kill basis (QUESTIONS #39, ADR-010 Amendment 1 s2): measured counted kills per mission where a complete run exists (data/reach/kill_basis.json),
otherwise the scan count scaled by the measured Nightfall counted/scan ratio (provisional). Used by gen_apworld_kills.py and gen_launcher_kills.py.
basis(entry, kb) -> (normal basis, legendary basis); the Legendary figure is always > 0 (measured or provisional), so kill_ids.basis_for returns it as is."""


def basis(entry, kb):
    m = kb['measured'].get(entry['mission'])
    if m:
        return m['normal'], m['legendary']
    r = kb['provisional_ratio']
    return entry['normal'] * r['normal'][0] // r['normal'][1], entry['legendary'] * r['legendary'][0] // r['legendary'][1]


def is_measured(mission, kb):
    return mission in kb['measured']
