import sys, json
sys.path.insert(0, '.')

from core.graphql_parser import parse_all_json, _extract_author, _extract_caption, parse_generic_post_search

base = r'data\exports\graphql_raw_20260713_152902'

# Check the large files
for fname in ['graphql_0007.json', 'graphql_0010.json', 'graphql_0011.json']:
    path = f'{base}/{fname}'
    text = open(path, encoding='utf-8', errors='replace').read()
    objs = parse_all_json(text)
    print(f'\n=== {fname}: {len(objs)} JSON objects ===')
    for i, obj in enumerate(objs[:3]):
        print(f'  Object {i}:')
        print(f'    Top keys: {list(obj.keys())}')
        d = obj.get('data', {})
        print(f'    data keys: {list(d.keys())[:10]}')
        if 'serpResponse' in d:
            sr = d['serpResponse']
            print(f'    serpResponse keys: {list(sr.keys())[:10]}')
            results = sr.get('results', {})
            if isinstance(results, dict):
                edges = results.get('edges', [])
                print(f'    results keys: {list(results.keys())[:10]}')
                print(f'    edges count: {len(edges)}')
                if edges:
                    e0 = edges[0]
                    print(f'    edge 0 keys: {list(e0.keys())[:10]}')
                    story = None
                    for ek in ['rendering_strategy', 'story', 'node', 'result']:
                        if ek in e0:
                            sub = e0[ek]
                            if isinstance(sub, dict):
                                print(f'    edge.{ek} keys: {list(sub.keys())[:10]}')
                                if 'view_model' in sub:
                                    vm = sub['view_model']
                                    print(f'      view_model keys: {list(vm.keys())[:10]}')
                                    if 'click_model' in vm:
                                        cm = vm['click_model']
                                        print(f'        click_model keys: {list(cm.keys())[:10]}')
                                        if 'story' in cm:
                                            s = cm['story']
                                            print(f'          story.__typename: {s.get("__typename")}')
                                            print(f'          story.id: {s.get("id")}')
                                            print(f'          story actors: {s.get("actors", [{}])[0].get("name") if s.get("actors") else "NONE"}')
                                if 'story' in sub:
                                    s = sub['story']
                                    print(f'      story.__typename: {s.get("__typename")}')
                                    print(f'      story.id: {s.get("id")}')
                                    print(f'      story actors: {s.get("actors", [{}])[0].get("name") if s.get("actors") else "NONE"}')
                                if 'id' in sub or '__typename' in sub:
                                    print(f'      direct: {sub.get("__typename")} id={sub.get("id")}')
        else:
            # Try other paths
            for k in d:
                if k not in ('viewer', 'client_subscription'):
                    print(f'    data.{k} type: {type(d[k]).__name__}')
                    if isinstance(d[k], dict):
                        print(f'      keys: {list(d[k].keys())[:10]}')

print('\n\n=== Extract test on raw text ===')
for fname in ['graphql_0010.json', 'graphql_0011.json']:
    path = f'{base}/{fname}'
    text = open(path, encoding='utf-8', errors='replace').read()
    objs = parse_all_json(text)
    print(f'\n{fname}: {len(objs)} objects')
    posts = parse_generic_post_search(objs[0])
    print(f'generic parser found: {len(posts)} posts')
    for p in posts[:5]:
        print(f'  author={p["author_name"]!r:20s} pid={p["post_id"]!r:20s} caption={p["caption"][:40]!r}')
