// Turns scored signs into plain sentences. `t` looks up a text key.

const list = (items, type) => new Intl.ListFormat('en', { type }).format(items);

/** {lead, lines}: the main reason in one sentence, and every sign as a line. */
export function describeSigns(signs, t) {
  const named = signs.find((s) => ['brandAddress', 'commonBrandAddress', 'lookalike'].includes(s.id));
  const lines = [];
  for (const sign of signs) {
    switch (sign.id) {
      case 'brandAddress':
      case 'commonBrandAddress':
        lines.push(t('signBrandAddress', sign.brand, sign.site));
        break;
      case 'lookalike':
        lines.push(t('signLookalike', sign.site, sign.brand));
        break;
      case 'claimsBrand':
        if (named?.brand !== sign.brand) lines.push(t('signClaimsBrand', sign.brand, sign.site));
        break;
      case 'cheapEnding':
        lines.push(t('signCheapEnding', `.${sign.ending}`));
        break;
      case 'riskyPayment':
        lines.push(t('signRiskyPayment'));
        break;
      case 'deepDiscounts':
        lines.push(t('signDeepDiscounts', sign.count));
        break;
      case 'closingSale':
        lines.push(t('signClosingSale'));
        break;
      case 'missingSome':
      case 'missingAll': {
        const names = { phone: t('detailPhone'), street: t('detailStreet'), company: t('detailCompany') };
        const missing = sign.missing.filter((key) => names[key]).map((key) => names[key]);
        if (missing.length) lines.push(t('signMissing', list(missing, 'disjunction')));
        if (sign.missing.includes('webmail')) lines.push(t('signWebmail'));
        break;
      }
      case 'deadSocial':
        lines.push(t('signDeadSocial'));
        break;
      case 'ageMonth':
      case 'ageHalfYear':
        lines.push(t('signNewAddress'));
        break;
      default:
    }
  }
  const brand = named || signs.find((s) => s.id === 'claimsBrand');
  return { lead: brand ? t('cautionLeadBrand', brand.brand, brand.site) : t('cautionLeadGeneral'), lines };
}

/** "Registered Dec 5, 2026 (12 days ago)." */
export function describeAge(registeredAt, t, now = Date.now()) {
  const days = Math.max(0, Math.floor((now - registeredAt) / 86400000));
  const [count, unit] = days < 60 ? [days, 'day'] : days < 730 ? [Math.floor(days / 30.44), 'month'] : [Math.floor(days / 365.25), 'year'];
  const ago = new Intl.RelativeTimeFormat('en', { numeric: 'auto' }).format(-count, unit);
  return t('ageResult', new Intl.DateTimeFormat('en', { dateStyle: 'medium' }).format(registeredAt), ago);
}
