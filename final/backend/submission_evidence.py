"""Read-only presentation of fitted model evidence. Never changes fitted parameters."""
from collections import Counter
import math
import numpy as np
from .analysis import subsequence
from .event_contract import ALLOWED_ROUTE_TEMPLATES


def safe_sequence(seq):
    return bool(seq) and all(route in ALLOWED_ROUTE_TEMPLATES for route in seq)


def profile_summary(model):
    km, db = model['kmeans'], model['dbscan']
    labels = Counter(map(int, km.labels_))
    density = Counter(map(int, db.labels_))
    centers = model['scaler'].inverse_transform(km.cluster_centers_)
    names = list(model['features'])
    def original(row, key, logged=False):
        if key not in names:
            return None
        v = float(row[names.index(key)])
        return round(math.expm1(v) if logged else v, 4)
    patterns = [{'sequence': list(p['sequence']), 'support_count': int(p['support_count']),
                 'relative_support': float(p['relative_support'])} for p in model['patterns']
                if safe_sequence(p['sequence'])]
    pairs = [{'sequence': list(pair), 'count': int(count)} for pair, count in
             sorted((model.get('route_transition_reference') or {}).items(), key=lambda x: (-x[1], x[0]))
             if safe_sequence(pair)]
    return {'model_version': model['version'], 'seed': int(model['random_seed']),
            'normal_train_windows': int(model['train_normal_windows']),
            'scaler': type(model['scaler']).__name__,
            'thresholds': {k: float(v) for k, v in model['thresholds'].items()},
            'kmeans': [{'cluster': i, 'windows': labels[i], 'center_requests': original(c, 'log_request_count', True),
                        'center_p95_ms': original(c, 'log_p95_ms', True), 'center_rate_4xx': original(c, 'rate_4xx'),
                        'center_rate_5xx': original(c, 'rate_5xx')} for i, c in enumerate(centers)],
            'dbscan': {'eps': float(db.eps), 'min_samples': int(db.min_samples),
                       'noise_ratio': float(model['dbscan_noise_ratio']),
                       'fallback': bool(model['dbscan_no_core_fallback']),
                       'clusters': [{'cluster': i, 'windows': count} for i, count in sorted(density.items())]},
            'patterns': patterns, 'normal_transitions': pairs[:20],
            'transition_candidate': bool(model.get('transition_candidate')),
            'train_sequence_groups': int(model['train_sequence_groups']),
            'common_routes': sorted(r for r in model['common_routes'] if r in ALLOWED_ROUTE_TEMPLATES)}


def alarm_evidence(model, row, vector, signals, i, bucket):
    """Evidence of an already-made decision; no new inference or threshold selection."""
    z = model['scaler'].transform(np.asarray(vector).reshape(1,-1))
    kd = np.linalg.norm(z[0] - model['kmeans'].cluster_centers_, axis=1)
    dd, idx = model['core_nn'].kneighbors(z)
    db = model['dbscan']
    core_indices = db.core_sample_indices_
    core_label = None if not len(core_indices) else int(db.labels_[core_indices[int(idx[0,0])]])
    sequences = [s for s in row['sequences'] if safe_sequence(s)]
    matched = [{'sequence': list(p['sequence']), 'support_count': int(p['support_count'])}
               for p in model['patterns'] if safe_sequence(p['sequence']) and any(subsequence(p['sequence'],s) for s in sequences)][:8]
    known = model.get('route_transition_reference') or {}
    transitions = Counter((a,b) for s in sequences for a,b in zip(s,s[1:]) if known and (a,b) not in known)
    m3 = bool(signals['m3_available'][i])
    denom = 1.0 if m3 else .8
    contributions = {'M1': .30*float(signals['m1'][i])/denom, 'M2': .50*float(signals['m2'][i])/denom,
                     'M3': .20*float(signals['m3'][i])/denom if m3 else None}
    # Only allowlisted route templates and non-identifying fields; no event/session IDs.
    examples = [{'occurred_at': at.isoformat(), 'method': ev['method'], 'route': ev['route'],
                 'status': int(ev['status']), 'duration_ms': float(ev['duration_ms'])}
                for at,ev in sorted(bucket, key=lambda x: x[0])[:3] if ev['route'] in ALLOWED_ROUTE_TEMPLATES]
    return {'model_version': model['version'], 'model_seed': int(model['random_seed']),
            'weighted_contributions': {k: round(v, 6) if v is not None else None for k,v in contributions.items()},
            'cluster_context': {'kmeans_cluster': int(np.argmin(kd)), 'kmeans_distance': round(float(np.min(kd)),5),
                'dbscan_nearest_core_cluster': core_label, 'dbscan_distance': round(float(dd[0,0]),5),
                'within_core_eps': bool(core_label is not None and dd[0,0] <= db.eps),
                'utc_hour': int(row['minute'][11:13])},
            'pattern_evidence': {'status': 'available' if m3 else 'no_data', 'matched_patterns': matched,
                'normal_transition_reference_available': bool(known),
                'unseen_transitions': [{'sequence': list(pair), 'count': int(n)} for pair,n in transitions.most_common(8)]},
            'safe_event_examples': examples}
