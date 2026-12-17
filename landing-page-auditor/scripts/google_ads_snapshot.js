// v1.2.0
// CONFIG — run inside one Google Ads client account; no campaign mutations.
const CONFIG = {
  dryRun: true, // Log a preview; false enables writes only to the configured spreadsheet.
  collectMarketingContext: false, // Opt in to search terms, physical countries, location settings and action metrics.
  spreadsheetUrl: '', // Existing Google Sheet URL owned/authorized by the operator.
  lookbackDays: 28, // Performance window ending yesterday in the account timezone.
  maxRows: 10000, // Per-query cap; overflow fails before any sheet write.
  previewRows: 2, // Rows per table shown in dry-run logs.
  keywordSheet: 'KeywordSnapshots', // Append-only keyword diagnostics and performance.
  adSheet: 'AdSnapshots', // Separate RSA assets and URL context; not served combinations.
  runSheet: 'SnapshotRuns', // Completion ledger; only completed runs are imported.
  version: '1.2.0', // Export schema; keyword/ad columns remain compatible with v1.1.
  contextTables: { // Additional exports; no keyword/geo or action-cost allocation is invented.
    terms: {sheet:'SearchTermSnapshots',headers:['snapshot_id','customer_id','campaign_id','ad_group_id','criterion_id','search_term','window_start','window_end','currency','impressions','clicks','cost'],
      fields:['customer.id','campaign.id','ad_group.id','segments.keyword.ad_group_criterion','search_term_view.search_term','metrics.impressions','metrics.clicks','metrics.cost_micros'],from:'search_term_view'},
    geo: {sheet:'UserCountrySnapshots',headers:['snapshot_id','customer_id','campaign_id','location_id','location_basis','window_start','window_end','currency','impressions','clicks','cost','targeting_location'],
      fields:['customer.id','campaign.id','user_location_view.country_criterion_id','user_location_view.targeting_location','metrics.impressions','metrics.clicks','metrics.cost_micros'],from:'user_location_view'},
    targets: {sheet:'LocationTargetSnapshots',headers:['snapshot_id','customer_id','campaign_id','location_id','excluded','positive_geo_target_type'],
      fields:['customer.id','campaign.id','campaign_criterion.location.geo_target_constant','campaign_criterion.negative','campaign.geo_target_type_setting.positive_geo_target_type'],from:'campaign_criterion'},
    commercial: {sheet:'ConversionActionSnapshots',headers:['snapshot_id','customer_id','campaign_id','action_name','action_resource','window_start','window_end','currency','conversions','conversion_value','primary','outcome','value_type','attribution_window_days','tracking_verified','deduplicated'],
      fields:['customer.id','campaign.id','segments.conversion_action_name','segments.conversion_action','metrics.conversions','metrics.conversions_value'],from:'campaign'}
  },
  keywordFields: [ // GAQL fields; Google Ads Scripts selects its supported API version.
    'customer.id','campaign.id','campaign.name','ad_group.id','ad_group.name',
    'ad_group_criterion.criterion_id','ad_group_criterion.keyword.text',
    'ad_group_criterion.keyword.match_type','ad_group_criterion.final_urls',
    'ad_group_criterion.final_mobile_urls','ad_group_criterion.quality_info.quality_score',
    'ad_group_criterion.quality_info.creative_quality_score',
    'ad_group_criterion.quality_info.post_click_quality_score',
    'ad_group_criterion.quality_info.search_predicted_ctr',
    'metrics.impressions','metrics.clicks','metrics.cost_micros',
    'metrics.conversions','metrics.conversions_value'
  ],
  adFields: [ // RSA context collected independently from keyword performance.
    'customer.id','campaign.id','ad_group.id','ad_group_ad.ad.id',
    'ad_group_ad.ad.final_urls','ad_group_ad.ad.final_mobile_urls',
    'ad_group_ad.ad.responsive_search_ad.headlines',
    'ad_group_ad.ad.responsive_search_ad.descriptions'
  ],
  keywordHeaders: ['snapshot_id','captured_at_utc','account_date','account_timezone','currency',
    'window_start','window_end','customer_id','campaign_id','campaign_name','ad_group_id','ad_group_name',
    'criterion_id','keyword','match_type','keyword_final_urls','keyword_mobile_urls',
    'quality_score','ad_relevance','landing_page_experience','expected_ctr',
    'impressions','clicks','cost','conversions','conversion_value'], // Keyword CSV schema.
  adHeaders: ['snapshot_id','customer_id','campaign_id','ad_group_id','ad_id',
    'final_urls','mobile_urls','headlines','descriptions'], // Ad CSV schema.
  runHeaders: ['snapshot_id','captured_at_utc','customer_id','schema_version','status',
    'keyword_rows','ad_rows','search_term_rows','geo_rows','target_rows','commercial_rows'], // Ledger CSV schema.
  microsPerUnit: 1000000, // GAQL cost_micros conversion; applied exactly once.
  dayMs: 86400000 // Calendar date arithmetic operates on an already-local ISO date.
};

function utcOffsetDate(isoDate, offset) {
  return new Date(Date.parse(isoDate + 'T00:00:00Z') + offset * CONFIG.dayMs).toISOString().slice(0,10);
}
function buildQueries(today) {
  if (!Number.isInteger(CONFIG.lookbackDays) || CONFIG.lookbackDays < 1 || !Number.isInteger(CONFIG.maxRows) || CONFIG.maxRows < 1) {
    throw new Error('lookbackDays and maxRows must be positive integers');
  }
  const start = utcOffsetDate(today, -CONFIG.lookbackDays);
  const end = utcOffsetDate(today, -1);
  const common = "campaign.advertising_channel_type = 'SEARCH' AND campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'";
  return {
    start, end,
    keywords: 'SELECT ' + CONFIG.keywordFields.join(', ') + ' FROM keyword_view WHERE ' + common +
      " AND ad_group_criterion.status = 'ENABLED' AND ad_group_criterion.negative = FALSE" +
      " AND metrics.impressions > 0 AND segments.date BETWEEN '" + start + "' AND '" + end + "' LIMIT " + (CONFIG.maxRows + 1),
    ads: 'SELECT ' + CONFIG.adFields.join(', ') + ' FROM ad_group_ad WHERE ' + common +
      " AND ad_group_ad.status = 'ENABLED' AND ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD' LIMIT " + (CONFIG.maxRows + 1)
  };
}
function boundedRead(query) {
  const it = AdsApp.search(query);
  const rows = [];
  while (it.hasNext()) {
    rows.push(it.next());
    if (rows.length > CONFIG.maxRows) throw new Error('Query cap exceeded; no snapshot written. Narrow scope or increase maxRows.');
  }
  return rows;
}
function blank(value) { return value == null ? '' : value; }
function arrayJson(value) { return JSON.stringify(value || []); }
function keywordRecord(row, meta) {
  const k = row.adGroupCriterion;
  const q = k.qualityInfo || {};
  const m = row.metrics || {};
  return [meta.id,meta.at,meta.today,meta.timezone,meta.currency,meta.start,meta.end,
    String(row.customer.id),String(row.campaign.id),row.campaign.name,String(row.adGroup.id),row.adGroup.name,
    String(k.criterionId),k.keyword.text,k.keyword.matchType,arrayJson(k.finalUrls),arrayJson(k.finalMobileUrls),
    blank(q.qualityScore),blank(q.creativeQualityScore),blank(q.postClickQualityScore),blank(q.searchPredictedCtr),
    Number(m.impressions || 0),Number(m.clicks || 0),Number(m.costMicros || 0)/CONFIG.microsPerUnit,
    Number(m.conversions || 0),Number(m.conversionsValue || 0)];
}
function adRecord(row, meta) {
  const a = row.adGroupAd.ad;
  const rsa = a.responsiveSearchAd || {};
  return [meta.id,String(row.customer.id),String(row.campaign.id),String(row.adGroup.id),String(a.id),
    arrayJson(a.finalUrls),arrayJson(a.finalMobileUrls),
    arrayJson((rsa.headlines || []).map(x => x.text)),arrayJson((rsa.descriptions || []).map(x => x.text))];
}
function contextQuery(name, meta) {
  const table=CONFIG.contextTables[name];
  let where="campaign.advertising_channel_type = 'SEARCH' AND campaign.status = 'ENABLED'";
  if(name==='targets') where+=" AND campaign_criterion.type = 'LOCATION'";
  else where+=" AND segments.date BETWEEN '"+meta.start+"' AND '"+meta.end+"'";
  if(name==='terms' || name==='geo') where+=' AND metrics.impressions > 0';
  return 'SELECT '+table.fields.join(', ')+' FROM '+table.from+' WHERE '+where+' LIMIT '+(CONFIG.maxRows+1);
}
function contextRecord(name, r, m) {
  const base=[m.id,String(r.customer.id),String(r.campaign.id)];
  const window=[m.start,m.end,m.currency];const stats=r.metrics||{};
  const traffic=[Number(stats.impressions||0),Number(stats.clicks||0),Number(stats.costMicros||0)/CONFIG.microsPerUnit];
  if(name==='terms') {
    const resource=((r.segments||{}).keyword||{}).adGroupCriterion||'';
    return base.concat([String(r.adGroup.id),resource.includes('~')?resource.split('~').pop():'',r.searchTermView.searchTerm],window,traffic);
  }
  if(name==='geo') return base.concat([String(r.userLocationView.countryCriterionId),'physical_country'],window,traffic,[String(r.userLocationView.targetingLocation)]);
  if(name==='targets') return base.concat([r.campaignCriterion.location.geoTargetConstant,String(r.campaignCriterion.negative),r.campaign.geoTargetTypeSetting.positiveGeoTargetType]);
  // Definition/verification cells intentionally blank; an analyst must confirm business meaning.
  return base.concat([r.segments.conversionActionName,r.segments.conversionAction],window,[Number(stats.conversions||0),Number(stats.conversionsValue||0),'','','','','','']);
}
function sheetFor(book, name, headers) {
  const sheet = book.getSheetByName(name) || book.insertSheet(name);
  if (sheet.getLastRow() === 0) sheet.getRange(1,1,1,headers.length).setValues([headers]);
  const current = sheet.getRange(1,1,1,headers.length).getValues()[0];
  if (JSON.stringify(current) !== JSON.stringify(headers)) throw new Error('Header mismatch: ' + name);
  return sheet;
}
function appendRows(sheet, rows) {
  if (!rows.length) return;
  const safe = rows.map(row => row.map(v => typeof v === 'string' && /^[=+@-]/.test(v) ? "'" + v : v));
  const range = sheet.getRange(sheet.getLastRow()+1,1,safe.length,safe[0].length);
  range.setNumberFormat('@'); // Preserve long identifiers and ISO timestamps as text.
  range.setValues(safe);
}
function main() {
  const account = AdsApp.currentAccount();
  const at = new Date().toISOString();
  const timezone = account.getTimeZone();
  const today = Utilities.formatDate(new Date(at), timezone, 'yyyy-MM-dd');
  const queries = buildQueries(today);
  const meta = {id:account.getCustomerId().replace(/-/g,'') + '_' + at,at,today,timezone,
    currency:account.getCurrencyCode(),start:queries.start,end:queries.end};
  // Buffer both bounded reads before writing; no partial collection is labelled complete.
  const keywords = boundedRead(queries.keywords).map(r => keywordRecord(r,meta));
  const ads = boundedRead(queries.ads).map(r => adRecord(r,meta));
  const context={};
  if(CONFIG.collectMarketingContext) Object.keys(CONFIG.contextTables).forEach(name=>{
    context[name]=boundedRead(contextQuery(name,meta)).map(r=>contextRecord(name,r,meta));
  });
  if (CONFIG.dryRun || (typeof AdsApp.getExecutionInfo === 'function' && AdsApp.getExecutionInfo().isPreview())) {
    Logger.log(JSON.stringify({mode:'dry_run',meta,keyword_rows:keywords.length,ad_rows:ads.length,
      keyword_preview:keywords.slice(0,CONFIG.previewRows),ad_preview:ads.slice(0,CONFIG.previewRows),
      context_counts:Object.fromEntries(Object.keys(context).map(k=>[k,context[k].length]))}));
    return;
  }
  if (!CONFIG.spreadsheetUrl) throw new Error('Set CONFIG.spreadsheetUrl');
  const book = SpreadsheetApp.openByUrl(CONFIG.spreadsheetUrl);
  const ks = sheetFor(book,CONFIG.keywordSheet,CONFIG.keywordHeaders);
  const adsSheet = sheetFor(book,CONFIG.adSheet,CONFIG.adHeaders);
  const runs = sheetFor(book,CONFIG.runSheet,CONFIG.runHeaders);
  appendRows(ks,keywords);
  appendRows(adsSheet,ads);
  Object.keys(context).forEach(name=>appendRows(sheetFor(book,CONFIG.contextTables[name].sheet,CONFIG.contextTables[name].headers),context[name]));
  SpreadsheetApp.flush();
  appendRows(runs,[[meta.id,meta.at,account.getCustomerId().replace(/-/g,''),CONFIG.version,'complete',keywords.length,ads.length,
    ...['terms','geo','targets','commercial'].map(k=>context[k]?context[k].length:'')]]);
  SpreadsheetApp.flush();
  Logger.log('Snapshot complete: ' + meta.id);
}
// Node fixture tests can import pure helpers without calling Google services.
if (typeof module !== 'undefined') module.exports = {CONFIG,main,buildQueries,keywordRecord,adRecord,contextQuery,contextRecord};
