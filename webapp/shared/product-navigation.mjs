export function productFragment(fragment) {
  const parts = fragment.split('/');
  if (!['produkte', 'antrag'].includes(parts[0]) || parts.length > 4) return null;
  try {
    const selection = parts.slice(1).map(decodeURIComponent);
    if (selection.some(value => !/^[a-zA-Z0-9._-]+$/.test(value))) return null;
    if (parts[0] === 'antrag' && selection.length !== 0 && selection.length !== 3) return null;
    return { page: parts[0] === 'produkte' ? 'product-catalog' : 'antrag', selection };
  } catch { return null; }
}

export function productPath(selection = [], application = false) {
  return '#/' + (application ? 'antrag' : 'produkte') + selection.map(id => '/' + encodeURIComponent(id)).join('');
}

export function findProductLevel(lines, selection = []) {
  const [lineId, productId, versionId] = selection;
  const line = lines.find(item => item.id === lineId);
  const product = line?.products.find(item => item.id === productId);
  const version = product?.versions.find(item => item.version === versionId);
  return { line, product, version, found: (!lineId || !!line) && (!productId || !!product) && (!versionId || !!version) };
}
