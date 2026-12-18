// Outside services to check a site yourself. Opened only by a click.

/** [[address, label]] for a domain. `t` looks up a text key. */
export function checkLinks(domain, t) {
  const d = encodeURIComponent(domain);
  return [
    [`https://transparencyreport.google.com/safe-browsing/search?url=${d}`, t('checkSafeBrowsing')],
    [`https://www.virustotal.com/gui/domain/${d}`, t('checkVirusTotal')],
    [`https://www.scamadviser.com/check-website/${d}`, t('checkScamAdviser')],
    ['https://www.bbb.org/scamtracker/lookupscam', t('checkBbb')],
  ];
}
