// v1.3.1
// CONFIG — Google Ads / Sheets mocks; all input rows are synthetic.
const {CONFIG,main,buildQueries,keywordRecord,adRecord,contextQuery,contextRecord} = require('../scripts/google_ads_snapshot.js');
const assert = require('node:assert/strict');
const META = {id:'fixture',at:'2026-12-16T12:00:00Z',today:'2026-12-16',timezone:'UTC',currency:'USD',start:'2026-11-18',end:'2026-12-15'}; // Snapshot context.
const KEYWORD = {customer:{id:'1234567890'},campaign:{id:'100',name:'Fixture'},adGroup:{id:'200',name:'Data'},
  adGroupCriterion:{criterionId:'300',keyword:{text:'data',matchType:'PHRASE'},finalUrls:[],qualityInfo:{qualityScore:3,creativeQualityScore:'ABOVE_AVERAGE',postClickQualityScore:'BELOW_AVERAGE',searchPredictedCtr:'BELOW_AVERAGE'}},
  metrics:{impressions:100,clicks:10,costMicros:12500000,conversions:2,conversionsValue:50}}; // Google camelCase fixture.
const AD = {customer:{id:'1234567890'},campaign:{id:'100'},adGroup:{id:'200'},adGroupAd:{ad:{id:'400',finalUrls:['https://example.com'],responsiveSearchAd:{headlines:[{text:'Invoicing'}],descriptions:[{text:'Start free trial'}]}}}}; // RSA fixture.

const query=buildQueries('2026-12-16');
assert.equal(query.start,'2026-11-18');assert.equal(query.end,'2026-12-15');
assert.ok(query.keywords.includes('FROM keyword_view'));assert.ok(query.keywords.includes('quality_info.post_click_quality_score'));
assert.ok(query.ads.includes("RESPONSIVE_SEARCH_AD"));
const kr=keywordRecord(KEYWORD,META);const kw=Object.fromEntries(CONFIG.keywordHeaders.map((h,i)=>[h,kr[i]]));
assert.equal(kw.cost,12.5);assert.equal(kw.customer_id,'1234567890');assert.equal(kw.landing_page_experience,'BELOW_AVERAGE');
const missing=structuredClone(KEYWORD);delete missing.adGroupCriterion.qualityInfo;
assert.equal(keywordRecord(missing,META)[CONFIG.keywordHeaders.indexOf('quality_score')],'');
assert.equal(adRecord(AD,META).length,CONFIG.adHeaders.length);
const TERM={customer:{id:'1234567890'},campaign:{id:'100'},adGroup:{id:'200'},segments:{keyword:{adGroupCriterion:'customers/1234567890/adGroupCriteria/200~300'}},searchTermView:{searchTerm:'invoicing software'},metrics:{impressions:10,clicks:2,costMicros:2500000}};
const GEO={customer:{id:'1234567890'},campaign:{id:'100'},userLocationView:{countryCriterionId:2840,targetingLocation:true},metrics:{impressions:10,clicks:2,costMicros:2500000}};
const TARGET={customer:{id:'1234567890'},campaign:{id:'100',geoTargetTypeSetting:{positiveGeoTargetType:'PRESENCE_OR_INTEREST'}},campaignCriterion:{location:{geoTargetConstant:'geoTargetConstants/2840'},negative:false}};
const COMMERCIAL={customer:{id:'1234567890'},campaign:{id:'100'},segments:{conversionActionName:'Qualified lead',conversionAction:'customers/1234567890/conversionActions/500'},metrics:{conversions:2,conversionsValue:200}};
const CONTEXT={terms:TERM,geo:GEO,targets:TARGET,commercial:COMMERCIAL};
Object.keys(CONTEXT).forEach(name=>assert.equal(contextRecord(name,CONTEXT[name],META).length,CONFIG.contextTables[name].headers.length));
assert.equal(contextRecord('terms',TERM,META)[4],'300');
assert.equal(contextRecord('geo',GEO,META)[4],'physical_country');
assert.equal(contextRecord('commercial',COMMERCIAL,META).at(-1),'');
assert.ok(contextQuery('terms',META).includes('segments.keyword.ad_group_criterion'));
assert.ok(contextQuery('geo',META).includes('FROM user_location_view'));

let externalWrites=0;const logs=[];
global.Logger={log:x=>logs.push(x)};
global.Utilities={formatDate:()=>META.today};
global.AdsApp={currentAccount:()=>({getCustomerId:()=> '123-456-7890',getTimeZone:()=> 'UTC',getCurrencyCode:()=> 'USD'}),
  search:q=>{const rows=q.includes('FROM keyword_view')?[KEYWORD]:[AD];let i=0;return{hasNext:()=>i<rows.length,next:()=>rows[i++]};}};
global.SpreadsheetApp={openByUrl:()=>{externalWrites++;throw new Error('Unexpected write');}};
main();assert.equal(externalWrites,0);assert.ok(logs[0].includes('dry_run'));
CONFIG.dryRun=false;global.AdsApp.getExecutionInfo=()=>({isPreview:()=>true});
main();assert.equal(externalWrites,0);delete global.AdsApp.getExecutionInfo;

const sheets={};const events=[];
function makeSheet(name){const rows=[];return{getLastRow:()=>rows.length,getRange:(r,c,n,w)=>({
  setNumberFormat:()=>{},getValues:()=>[rows[r-1]||[]],setValues:values=>{events.push(name);values.forEach((v,i)=>{rows[r-1+i]=v;});}}),rows};}
global.SpreadsheetApp={openByUrl:()=>({getSheetByName:n=>sheets[n],insertSheet:n=>(sheets[n]=makeSheet(n))}),flush:()=>{}};
CONFIG.dryRun=false;CONFIG.spreadsheetUrl='fixture-only';main();
assert.equal(sheets[CONFIG.runSheet].rows[1][4],'complete');assert.equal(events.at(-1),CONFIG.runSheet);
CONFIG.collectMarketingContext=true;
global.AdsApp.search=q=>{let row=q.includes('FROM keyword_view')?KEYWORD:q.includes('FROM ad_group_ad')?AD:q.includes('FROM search_term_view')?TERM:q.includes('FROM user_location_view')?GEO:q.includes('FROM campaign_criterion')?TARGET:COMMERCIAL;let i=0;return{hasNext:()=>i<1,next:()=>{i++;return row;}};};
main();assert.equal(sheets[CONFIG.contextTables.terms.sheet].rows.length,2);
assert.equal(sheets[CONFIG.contextTables.geo.sheet].rows[1][4],'physical_country');
assert.equal(sheets[CONFIG.runSheet].rows.at(-1)[7],1);assert.equal(events.at(-1),CONFIG.runSheet);
// A cap overflow must fail before writing even a header or completion marker.
let opened=false;CONFIG.maxRows=1;
global.SpreadsheetApp.openByUrl=()=>{opened=true;throw new Error('Unexpected write');};
global.AdsApp.search=()=>{let i=0;return{hasNext:()=>i<2,next:()=>{i++;return KEYWORD;}};};
assert.throws(()=>main(),/cap exceeded/);assert.equal(opened,false);
console.log('PASS: core and marketing query schemas, unit conversion, keyword resource mapping, physical countries, unverified action metadata, optional exports, dry-run/Preview isolation, completion ledger, cap overflow');
