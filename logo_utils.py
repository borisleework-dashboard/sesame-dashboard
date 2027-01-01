#!/usr/bin/env python3
"""Shared real vendor/product logo resolver & Sesame header emblems."""
__version__ = "1.0.0"

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.path.join(HERE, "assets", "logo-manifest.json")
LOGOS_JS_PATH = os.path.join(HERE, "assets", "logos.js")

# Sesame Dashboard header SVG emblems (grass-green Sesame character + context icon)
SESAME_HUB_SVG = (
    '<svg viewBox="0 0 40 40" width="38" height="38" aria-hidden="true">'
    '<rect width="40" height="40" rx="10" fill="#e8f5e9" stroke="#a5d6a7" stroke-width="1.2"/>'
    '<path d="M20 7c-7.2 0-12 4.9-12 11.6 0 6.5 4.5 11.4 12 11.4s12-4.9 12-11.4C32 11.9 27.2 7 20 7z" fill="#4caf50"/>'
    '<circle cx="15.8" cy="17.2" r="2.1" fill="#fff"/><circle cx="24.2" cy="17.2" r="2.1" fill="#fff"/>'
    '<circle cx="16.2" cy="17.4" r="1.05" fill="#1b2631"/><circle cx="24.6" cy="17.4" r="1.05" fill="#1b2631"/>'
    '<path d="M17.2 21.8c1.4 1.3 4.2 1.3 5.6 0" fill="none" stroke="#1b2631" stroke-width="1.5" stroke-linecap="round"/>'
    '<rect x="24" y="24" width="12" height="11" rx="2.5" fill="#1d4ed8" stroke="#fff" stroke-width="1.2"/>'
    '<path d="M26.5 28h7M26.5 31h4.5" stroke="#fff" stroke-width="1.3" stroke-linecap="round"/>'
    '</svg>'
)

SESAME_HW_SVG = (
    '<svg viewBox="0 0 40 40" width="38" height="38" aria-hidden="true">'
    '<rect width="40" height="40" rx="10" fill="#0f293a" stroke="#38bdf8" stroke-width="1.2"/>'
    '<path d="M20 6.5 31 12.5v12L20 30.5 9 24.5v-12L20 6.5z" fill="#164e63" stroke="#67e8f9" stroke-width="1.5"/>'
    '<path d="M9 12.5 20 18.5 31 12.5M20 18.5v12" fill="none" stroke="#67e8f9" stroke-width="1.4"/>'
    '<circle cx="29" cy="29" r="7.5" fill="#4caf50" stroke="#0f293a" stroke-width="1.5"/>'
    '<circle cx="26.8" cy="28.3" r="1.1" fill="#fff"/><circle cx="31.2" cy="28.3" r="1.1" fill="#fff"/>'
    '<path d="M27.3 31c1 .8 2.4.8 3.4 0" fill="none" stroke="#fff" stroke-width="1.1" stroke-linecap="round"/>'
    '</svg>'
)

SESAME_SW_SVG = (
    '<svg viewBox="0 0 40 40" width="38" height="38" aria-hidden="true">'
    '<rect width="40" height="40" rx="10" fill="#172554" stroke="#60a5fa" stroke-width="1.2"/>'
    '<rect x="7" y="9" width="24" height="17" rx="3" fill="#1e3a8a" stroke="#93c5fd" stroke-width="1.4"/>'
    '<path d="M12 15l3.5 3-3.5 3M17.5 21h5.5" fill="none" stroke="#67e8f9" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
    '<circle cx="29" cy="29" r="7.5" fill="#4caf50" stroke="#172554" stroke-width="1.5"/>'
    '<circle cx="26.8" cy="28.3" r="1.1" fill="#fff"/><circle cx="31.2" cy="28.3" r="1.1" fill="#fff"/>'
    '<path d="M27.3 31c1 .8 2.4.8 3.4 0" fill="none" stroke="#fff" stroke-width="1.1" stroke-linecap="round"/>'
    '</svg>'
)

SESAME_CALC_SVG = (
    '<svg viewBox="0 0 40 40" width="38" height="38" aria-hidden="true">'
    '<rect width="40" height="40" rx="10" fill="#eef2ff" stroke="#a5b4fc" stroke-width="1.2"/>'
    '<rect x="8" y="7" width="22" height="25" rx="3.5" fill="#1e40af"/>'
    '<rect x="11" y="10" width="16" height="5" rx="1.2" fill="#dbeafe"/>'
    '<circle cx="13.5" cy="19.5" r="1.5" fill="#fff"/><circle cx="19" cy="19.5" r="1.5" fill="#fff"/><circle cx="24.5" cy="19.5" r="1.5" fill="#93c5fd"/>'
    '<circle cx="13.5" cy="24.5" r="1.5" fill="#fff"/><circle cx="19" cy="24.5" r="1.5" fill="#fff"/><circle cx="24.5" cy="24.5" r="1.5" fill="#93c5fd"/>'
    '<circle cx="30" cy="30" r="7" fill="#4caf50" stroke="#eef2ff" stroke-width="1.4"/>'
    '<circle cx="28" cy="29.3" r="1" fill="#fff"/><circle cx="32" cy="29.3" r="1" fill="#fff"/>'
    '<path d="M28.4 31.8c.9.7 2.3.7 3.2 0" fill="none" stroke="#fff" stroke-width="1" stroke-linecap="round"/>'
    '</svg>'
)

LOGO_CSS = r"""
.vlogo{width:16px;height:16px;border-radius:4px;object-fit:contain;vertical-align:middle;flex:0 0 auto;background:#fff;padding:1px;box-shadow:0 0 0 1px rgba(15,23,42,.08)}
.vlogo-md{width:20px;height:20px;border-radius:5px}
.vlogo-lg{width:26px;height:26px;border-radius:6px;padding:2px}
.vlogo-fb{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:4px;color:#fff;font-size:9.5px;font-weight:800;line-height:1;flex:0 0 auto;letter-spacing:-.02em}
.vlogo-fb.md{width:20px;height:20px;font-size:11px;border-radius:5px}
.vlogo-fb.lg{width:26px;height:26px;font-size:13px;border-radius:6px}
.logo-pair{display:inline-flex;align-items:center;gap:3px;vertical-align:middle}
.logo-tags{display:flex;flex-wrap:wrap;gap:5px;margin-top:5px}
a.logo-tag,span.logo-tag{display:inline-flex;align-items:center;gap:5px;border-radius:999px;padding:2px 8px 2px 5px;font-size:11.5px;font-weight:650;line-height:1.35;text-decoration:none;border:1px solid #d5deed;background:#f8fafc;color:#1e293b;max-width:100%}
a.logo-tag:hover{background:#eef4ff;border-color:#93b4f5;color:#1d4ed8;text-decoration:none}
a.logo-tag .lt-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:210px}
a.logo-tag .lt-arr{font-size:10.5px;color:#1d4ed8;font-weight:800}
span.logo-tag{opacity:.88;cursor:default}
"""

# Dark-theme override for hardware.html & software.html
LOGO_CSS_DARK = r"""
.vlogo{width:16px;height:16px;border-radius:4px;object-fit:contain;vertical-align:middle;flex:0 0 auto;background:#fff;padding:1.5px;box-shadow:0 0 0 1px rgba(255,255,255,.16)}
.vlogo-md{width:20px;height:20px;border-radius:5px}
.vlogo-lg{width:26px;height:26px;border-radius:6px;padding:2px}
.vlogo-fb{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:4px;color:#fff;font-size:9.5px;font-weight:800;line-height:1;flex:0 0 auto}
.vlogo-fb.md{width:20px;height:20px;font-size:11px;border-radius:5px}
.vlogo-fb.lg{width:26px;height:26px;font-size:13px;border-radius:6px}
.logo-pair{display:inline-flex;align-items:center;gap:5px;vertical-align:middle}
.origin-tag{display:inline-flex;align-items:center;gap:3px;font-size:10.5px;font-weight:500;padding:1px 6px;border-radius:999px;background:rgba(148,163,184,.14);border:1px solid rgba(148,163,184,.25);color:#cbd5e1;white-space:nowrap;line-height:1.4;vertical-align:middle}
"""

ORIGINS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboard", "vendor_origins.json")

def emit_logos_js(minify=True):
    """Write publish/assets/logos.js once for the 4 published pages.

    Returns (relative_path, sha256_8) so callers can reference it with
    ``assets/logos.js?v=<hash>``. Standalone dashboard/*.html keep the inline
    copy (built by build.py / software build.py) so they stay single-file.
    """
    import publish_assets
    src = build_logo_js()
    if minify:
        src = publish_assets.minify_js_safe(src, "assets/logos.js")
    data = src.encode("utf-8")
    os.makedirs(os.path.dirname(LOGOS_JS_PATH), exist_ok=True)
    with open(LOGOS_JS_PATH, "wb") as f:
        f.write(data)
    return "assets/logos.js", publish_assets.sha8(data)


def logos_asset():
    """Always (re)emits assets/logos.js deterministically and returns (path, hash)."""
    return emit_logos_js()


def load_origins():
    if os.path.exists(ORIGINS_PATH):
        with open(ORIGINS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def load_manifest():
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def build_logo_js():
    """Return ES5-safe JS snippet defining window.sesameLogoImg / sesameLogoPair / resolveLogoSlug."""
    manifest = load_manifest()
    compact = {}
    for slug, info in manifest.items():
        compact[slug] = [info.get("domain", ""), info.get("label", slug), info.get("color", "#334155"), 1 if info.get("file") else 0]
    manifest_json = json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
    origins_json = json.dumps(load_origins(), ensure_ascii=False, separators=(",", ":"))

    return f"""
(function(){{
  var M = {manifest_json};
  var ORIGINS = {origins_json};
  // Ordered keyword rules: product-specific first, then vendor names
  var PROD_RULES = [
    ['esxi','vmware'],['vsphere','vmware'],['vcf','vmware'],['vcenter','vmware'],['vmware','vmware'],
    ['pingam','pingidentity'],['pingfederate','pingidentity'],['pingone','pingidentity'],['ping identity','pingidentity'],
    ['windows','windows'],['iis','windows'],['http.sys','windows'],['exchange','microsoft'],['office online','microsoft'],['sharepoint','microsoft'],['microsoft','microsoft'],
    ['chrome','chrome'],['chromium','chrome'],['android','android'],['gemini','google'],['google','google'],
    ['macos','apple'],['ios','apple'],['apple','apple'],
    ['red hat','redhat'],['rhel','redhat'],['openshift','redhat'],['rhcos','redhat'],
    ['ubuntu','canonical'],['canonical','canonical'],
    ['debian','debian'],['almalinux','almalinux'],['rocky linux','rockylinux'],['rocky','rockylinux'],
    ['suse','suse'],['sles','suse'],['linux kernel','linux'],['linux','linux'],
    ['proxmox','proxmox'],['grafana','grafana'],['gitlab','gitlab'],['github','github'],
    ['zimbra','zimbra'],['onlyoffice','onlyoffice'],['libreoffice','libreoffice'],
    ['drupal','drupal'],['mod_php','php'],['php','php'],['redis','redis'],['keycloak','keycloak'],
    ['apache http','apache'],['httpd','apache'],['next.js','nextjs'],['nextjs','nextjs'],
    ['adobe','adobe'],['sap netweaver','sap'],['sap','sap'],['claris','claris'],['filemaker','claris'],
    ['kubernetes','kubernetes'],['k8s','kubernetes'],['docker','docker'],['nginx','nginx'],
    ['postgresql','postgresql'],['postgres','postgresql'],['python','python'],['node.js','nodejs'],['ansible','ansible'],['terraform','terraform'],
    ['fortiweb','fortinet'],['fortios','fortinet'],['fortigate','fortinet'],['fortinet','fortinet'],
    ['asa','cisco'],['ftd','cisco'],['ios xe','cisco'],['ios xr','cisco'],['meraki','cisco'],['catalyst','cisco'],['nexus','cisco'],['cisco','cisco'],
    ['big-ip','f5'],['f5','f5'],
    ['arista','arista'],['eos','arista'],
    ['aruba','aruba'],['juniper mist','juniper'],['juniper','juniper'],['junos','juniper'],
    ['vxrail','dell'],['poweredge','dell'],['powerscale','dell'],['dell','dell'],
    ['hpe','hpe'],['proliant','hpe'],
    ['netapp','netapp'],['ontap','netapp'],['nutanix','nutanix'],['hitachi','hitachi'],
    ['everpure','everpure'],['pure storage','everpure'],
    ['barracuda','barracuda'],['acronis','acronis'],['veeam','veeam'],['okta','okta'],
    ['crowdstrike','crowdstrike'],['sentinelone','sentinelone'],['cloudflare','cloudflare'],
    ['datadog','datadog'],['splunk','splunk'],['elastic','elastic'],['mongodb','mongodb'],['mariadb','mariadb'],
    ['oracle','oracle'],['nvidia','nvidia'],['ubiquiti','ubiquiti'],['unifi','ubiquiti'],
    ['mikrotik','mikrotik'],['netgear','netgear'],['extreme','extreme'],['ruckus','ruckus'],
    ['check point','checkpoint'],['checkpoint','checkpoint'],['sophos','sophos'],['sonicwall','sonicwall'],
    ['commvault','commvault'],['rubrik','rubrik'],['cohesity','cohesity'],['druva','druva'],
    ['trend micro','trendmicro'],['trendmicro','trendmicro'],['zabbix','zabbix'],['solarwinds','solarwinds'],
    ['new relic','newrelic'],['dynatrace','dynatrace'],['snowflake','snowflake'],['databricks','databricks'],
    ['servicenow','servicenow'],['zoom','zoom'],['teamviewer','teamviewer'],['ivanti','ivanti'],['jamf','jamf'],
    ['citrix','citrix'],['netscaler','netscaler'],['broadcom','broadcom'],
    ['palo alto','paloaltonetworks'],['paloaltonetworks','paloaltonetworks'],
    ['ibm','ibm'],['huawei','huawei'],['h3c','h3c'],['lenovo','lenovo'],['supermicro','supermicro'],
    ['vast data','vastdata'],['scality','scality'],['ddn','ddn'],['infinidat','infinidat'],
    ['allied telesis','alliedtelesis'],['edgecore','edgecore'],['alcatel-lucent','ale'],['ale ','ale'],
    ['a10','a10'],['radware','radware'],['kemp','kemp'],['loadbalancer','loadbalancer'],
    ['peplink','peplink'],['cradlepoint','ericsson'],['ericsson','ericsson'],['versa','versa'],
    ['hillstone','hillstone'],['sangfor','sangfor'],['ruijie','ruijie'],['fs.com','fs'],['watchguard','watchguard'],
    ['forcepoint','forcepoint'],['nokia','nokia'],['xfusion','xfusion'],['ieit','ieit'],['array','array'],
    ['abnormal','abnormal'],['adaptiva','adaptiva'],['beyondtrust','beyondtrust'],['bitdefender','bitdefender'],
    ['chronosphere','chronosphere'],['cloudera','cloudera'],['controlup','controlup'],['coralogix','coralogix'],
    ['couchbase','couchbase'],['cyberark','cyberark'],['darktrace','darktrace'],['delinea','delinea'],
    ['edb','edb'],['eset','eset'],['exabeam','exabeam'],['firstup','firstup'],['flip','flipai'],
    ['fortra','fortra'],['graylog','graylog'],['gurucul','gurucul'],['hcl','hcl'],['hp inc','hp'],
    ['hycu','hycu'],['ironscales','ironscales'],['iru','iru'],['kandji','iru'],['jumpcloud','jumpcloud'],
    ['keepit','keepit'],['knowbe4','knowbe4'],['lakeside','lakeside'],['libra','libracyber'],
    ['logicmonitor','logicmonitor'],['manageengine','manageengine'],['mimecast','mimecast'],
    ['nexthink','nexthink'],['ninjaone','ninjaone'],['omnissa','omnissa'],['paessler','paessler'],
    ['proofpoint','proofpoint'],['rpost','rpost'],['rapid7','rapid7'],['retarus','retarus'],
    ['riverbed','riverbed'],['soti','soti'],['sailpoint','sailpoint'],['sciencelogic','sciencelogic'],
    ['staffbase','staffbase'],['sublime','sublime'],['sumo logic','sumologic'],['tanium','tanium'],
    ['document foundation','libreoffice'],['transmit','transmit'],['trellix','trellix'],['varonis','varonis'],
    ['workjam','workjam'],['bmc','bmc'],
    ['zte','zte'],['dptech','dptech'],['qianxin','qianxin'],['奇安信','qianxin'],
    ['venustech','venustech'],['啟明星辰','venustech'],['nsfocus','nsfocus'],['綠盟','nsfocus'],
    ['topsec','topsec'],['天融信','topsec'],['maipu','maipu'],['邁普','maipu'],
    ['sugon','sugon'],['曙光','sugon'],['kylinsoft','kylinsoft'],['麒麟','kylinsoft'],
    ['uniontech','uniontech'],['統信','uniontech'],['openeuler','openeuler'],
    ['openanolis','openanolis'],['龍蜥','openanolis'],['zstack','zstack'],['smartx','smartx'],
    ['aishu','aishu'],['愛數','aishu'],['scutech','scutech'],['鼎甲','scutech'],
    ['oceanbase','oceanbase'],['pingcap','pingcap'],['tidb','pingcap'],
    ['dameng','dameng'],['達夢','dameng'],['kingbase','kingbase'],['金倉','kingbase'],
    ['alibaba','alibabacloud'],['阿里','alibabacloud'],['tencent','tencentcloud'],['騰訊','tencentcloud'],
    ['360','360sec'],['coremail','coremail'],['feishu','feishu'],['飛書','feishu'],
    ['dingtalk','dingtalk'],['釘釘','dingtalk'],['wecom','wecom'],['企業微信','wecom'],
    ['kingsoft','wps'],['wps','wps'],['金山','wps'],['dbappsecurity','dbappsecurity'],['安恆','dbappsecurity'],
    ['bamboocloud','bamboocloud'],['竹雲','bamboocloud'],['leagsoft','leagsoft'],['聯軟','leagsoft']
  ];
  function escA(s){{ return String(s||'').replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }}
  function findSlug(text){{
    var s = ' ' + String(text||'').toLowerCase() + ' ';
    for(var i=0;i<PROD_RULES.length;i++){{
      if(s.indexOf(PROD_RULES[i][0]) >= 0){{ return PROD_RULES[i][1]; }}
    }}
    return '';
  }}
  window.sesameLogoImg = function(text, cls, title){{
    var slug = findSlug(text);
    var sizeCls = cls ? (' ' + cls) : '';
    var fbSize = (cls && cls.indexOf('lg')>=0) ? ' lg' : ((cls && cls.indexOf('md')>=0) ? ' md' : '');
    if(slug && M[slug]){{
      var info = M[slug];
      var dom = info[0], lab = title || info[1], col = info[2], hasLocal = info[3];
      var src = hasLocal ? ('assets/logos/' + slug + '.png') : '';
      var ch = escA((lab || '?').charAt(0).toUpperCase());
      if(!src){{ return '<span class="vlogo-fb' + fbSize + '" style="background:' + col + '" title="' + escA(lab) + '">' + ch + '</span>'; }}
      return '<im' + 'g class="vlogo' + sizeCls + '" s' + 'rc="' + escA(src) + '" alt="' + escA(lab) + '" title="' + escA(lab) + '" loading="lazy" ' +
        'onerror="this.outerHTML=\\'<span class=&quot;vlogo-fb' + fbSize + '&quot; style=&quot;background:' + col + '&quot;>' + ch + '</span>\\';">';
    }}
    var t = String(text||'').replace(/^\\s+|\\s+$/g,'');
    if(!t){{ return ''; }}
    var ch2 = escA(t.charAt(0).toUpperCase());
    return '<span class="vlogo-fb' + fbSize + '" style="background:#475569" title="' + escA(t) + '">' + ch2 + '</span>';
  }};
  window.sesameLogoPair = function(vendor, product, cls){{
    var sV = findSlug(vendor);
    var sP = findSlug(product);
    if(sV && sP && sV !== sP){{
      return '<span class="logo-pair">' + window.sesameLogoImg(vendor, cls, vendor) + window.sesameLogoImg(product, cls, product) + '</span>';
    }}
    return window.sesameLogoImg(sP ? product : (vendor || product), cls, (vendor && product) ? (vendor + ' · ' + product) : (vendor || product));
  }};
  window.sesameLogoSlug = findSlug;
  window.sesameOrigin = function(vendor){{
    var v = String(vendor||'').replace(/^\\s+|\\s+$/g,'');
    if(!v) return '';
    if(ORIGINS[v]) return ORIGINS[v];
    var vl = v.toLowerCase();
    for(var k in ORIGINS){{
      if(Object.prototype.hasOwnProperty.call(ORIGINS, k) && k.toLowerCase() === vl) return ORIGINS[k];
    }}
    return '';
  }};
  window.sesameOriginTag = function(vendor){{
    var o = window.sesameOrigin(vendor);
    return o ? '<span class="origin-tag" title="廠商所在地：' + escA(o) + '">' + escA(o) + '</span>' : '';
  }};
}})();
"""
