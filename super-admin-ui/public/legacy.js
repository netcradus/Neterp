
var PL={Starter:[3,2],Medium:[10,5],Premium:[50,10],Enterprise:["",""]};

// Netryx Subscription Plans - Demo Configuration
var PLAN_CONFIG = {
 Starter: {
  description: "Essential ERP tools for startups and small businesses.",
  monthly: 299,
  quarterly: 852,
  halfYearly: 1615,
  yearly: 3050,
  users: 3,
  storage: 2,
  sectors: 1,
  chat: false,
  active: true
 },
 Medium: {
  description: "Flexible ERP tools for growing businesses.",
  monthly: 699,
  quarterly: 1992,
  halfYearly: 3775,
  yearly: 7130,
  users: 10,
  storage: 5,
  sectors: 3,
  chat: true,
  active: true
 },
 Premium: {
  description: "Advanced ERP for expanding organizations.",
  monthly: 1499,
  quarterly: 4272,
  halfYearly: 8095,
  yearly: 15290,
  users: 50,
  storage: 10,
  sectors: 10,
  chat: true,
  active: true
 },
 Enterprise: {
  description: "Custom ERP solution for large organizations.",
  monthly: null,
  quarterly: null,
  halfYearly: null,
  yearly: null,
  users: "Custom",
  storage: "Custom",
  sectors: "Custom",
  chat: true,
  active: true
 }
};

var PLAN_CYCLES = [
 {key:"monthly",label:"1 Month"},
 {key:"quarterly",label:"3 Months"},
 {key:"halfYearly",label:"6 Months"},
 {key:"yearly",label:"12 Months"}
];

var PLAN_ADDONS = [
 {name:"Extra Storage",unit:"Per 10 GB",price:99,availability:"All plans"},
 {name:"Extra Users",unit:"Per user",price:49,availability:"All plans"},
 {name:"Chat",unit:"Per tenant",price:99,availability:"Medium and above"},
 {name:"Extra Sector",unit:"Per sector",price:149,availability:"All plans"}
];
var S={"E-Commerce":["Products,Customers,Orders,Payments,Returns,Inventory","Sales & Revenue,Orders,Customers,Low Stock,Returns"],"Retail":["Products,Customers,Sales,Inventory","Sales & Revenue,Orders,Customers,Low Stock,Returns"],"Finance & Accounting":["Accounts,Invoices,Expenses,Payments,Reports","Revenue,Expenses,Profit,Receivables,Payables"],"Banking & Payments":["Bank Accounts,Reconciliation,Payments","Bank Balance,Transactions,Incoming / Outgoing,Pending Reconciliation"],"Sales & CRM":["Leads,Opportunities,Customers,Sales","Leads,Opportunities,Sales,Conversion,Follow-ups"],"Purchasing & Procurement":["Suppliers,Purchase Requests,Purchase Orders,Goods Receipt,Payments","Purchase Value,Pending Orders,Suppliers,Pending Receipts,Payables"],"Inventory & Warehouse":["Products,Warehouses,Stock,Receiving & Dispatch","Total Stock,Stock Value,Low Stock,Warehouse Stock"],"Real Estate":["Properties,Units,Tenants,Leases,Maintenance","Properties,Occupancy,Rent Collection,Pending Rent,Maintenance"],"Hospital / Healthcare":["Patients,Doctors,Appointments,Admissions,Billing","Patients,Appointments,Admissions,Available Beds,Revenue"],"School / Education":["Students,Teachers,Classes,Attendance,Fees,Exams","Students,Attendance,Fees,Exams,Classes"],"Restaurant / Food Service":["Menu,Tables,Orders,Kitchen,Billing","Sales,Orders,Tables,Kitchen Orders,Inventory"],"Food Delivery":["Restaurants,Customers,Orders,Delivery,Delivery Partners","Orders,Revenue,Active Deliveries,Delivery Partners"],"Travel & Tourism":["Packages,Hotels,Transport,Bookings,Customers","Bookings,Revenue,Upcoming Trips,Customers,Cancellations"],"Booking & Reservations":["Services,Availability,Customers,Reservations,Payments","Bookings,Revenue,Upcoming Reservations,Cancellations"],"Enterprise / Corporate":["Companies & Branches,Employees,Projects,Assets,Expenses","Employees,Projects,Expenses,Assets,Approvals"],"HR & Payroll":["Employees,Attendance,Leave,Payroll","Employees,Attendance,Leave,Payroll,Approvals"],"Logistics & Transportation":["Shipments,Vehicles,Drivers,Routes,Tracking","Shipments,Deliveries,Vehicles,Drivers,Tracking"],"Manufacturing":["Products,Bill of Materials,Production,Quality Control,Inventory","Production,Orders,Inventory,Raw Materials,Production Status"],"Construction":["Projects,Sites,Contractors,Materials,Expenses","Projects,Sites,Costs,Materials,Progress"],"Hospitality / Hotels":["Rooms,Guests,Reservations,Housekeeping,Billing","Occupancy,Reservations,Revenue,Available Rooms,Check-ins / Check-outs"]};
var SEC=Object.keys(S),M=function(s){return S[s][0].split(",")},K=function(s){return S[s][1].split(",")};
var PN=["Dashboard","Chat","Email","Calendar","To Do","Kanban Board","Task","Event","Files","Workflow & Approvals","Reports"];
var SA=["Dashboard","Tenants","Plans","Billing"],SM=["Sector packs","Usage and storage","Backups","Support requests","Announcements","Platform team","System health"];
var APPS=["Calendar","To Do","Kanban Board","Task","Event","Files","Layout"];
var T=[];
var TENANT_PLANS=[];
var U=[{n:"Neha Rao",e:"neha@sunrise.com",r:"Admin",ph:"98xxxxxx01",ds:"Owner",p:PN.slice()},{n:"Riya Sharma",e:"riya@sunrise.com",r:"Sales Head",ph:"98xxxxxx02",ds:"Sales",p:["Dashboard","Calendar","To Do","Email","Files","Workflow & Approvals","Reports"]},{n:"Arjun Mehta",e:"arjun@sunrise.com",r:"Staff",ph:"98xxxxxx03",ds:"Booking agent",p:["Dashboard","Calendar","To Do","Files"]}];
var seq=0,tsort="new",tq="",tstatus="";
var SO=[["new","Newest first"],["old","Oldest first"],["az","Name A to Z"],["za","Name Z to A"],["exp","Expiry soonest"],["st","Status"]];
var LIM=10,SUB="Travel & Tourism",login="super",role="super",cur="sa:Dashboard",openS=SUB;
var $=function(i){return document.getElementById(i)},nav=$("nav"),q=$("q");

function navIcon(n){
 var k=(n||"").toLowerCase(),p="";
 if(k.indexOf("dashboard")>-1)p='<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>';
 else if(k.indexOf("user")>-1||k.indexOf("member")>-1)p='<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>';
 else if(k.indexOf("chat")>-1)p='<path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8z"/>';
 else if(k.indexOf("email")>-1)p='<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>';
 else if(k.indexOf("calendar")>-1||k.indexOf("event")>-1)p='<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>';
 else if(k.indexOf("task")>-1||k.indexOf("to do")>-1||k.indexOf("kanban")>-1)p='<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>';
 else if(k.indexOf("setting")>-1)p='<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.7 1.7-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5v.2h-2.4v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1L8 17l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H6.7v-2.4h.2a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9L8 8.6l1.7-1.7.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.5v-.2h2.4v.2a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1 1.7 1.7-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1h.2V14h-.2a1.7 1.7 0 0 0-1.4 1z"/>';
 else if(k.indexOf("tenant")>-1)p='<path d="M3 21h18M5 21V7l7-4 7 4v14M9 9h.01M15 9h.01M9 13h.01M15 13h.01M10 21v-4h4v4"/>';
 else if(k.indexOf("billing")>-1||k.indexOf("plan")>-1)p='<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h3"/>';
 else if(k.indexOf("workflow")>-1||k.indexOf("approval")>-1)p='<circle cx="6" cy="6" r="3"/><circle cx="18" cy="18" r="3"/><path d="M9 6h4a3 3 0 0 1 3 3v6a3 3 0 0 0 3 3"/>';
 else if(k.indexOf("file")>-1||k.indexOf("report")>-1)p='<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/>';
 else if(/e-commerce|retail/i.test(k))p='<path d="M3 3h2l2 13h11l3-9H6"/><circle cx="9" cy="20" r="1"/><circle cx="17" cy="20" r="1"/> ';
 else if(/finance|banking/i.test(k))p='<path d="M3 9l9-6 9 6M5 10v9m5-9v9m4-9v9m5-9v9M3 21h18"/> ';
 else if(/sales|crm/i.test(k))p='<circle cx="9" cy="7" r="4"/><path d="M2 21v-2a7 7 0 0 1 14 0v2M19 8v6m-3-3h6"/> ';
 else if(/purchasing|procurement/i.test(k))p='<path d="M4 4h16v16H4zM8 8h8M8 12h8M8 16h5"/> ';
 else if(/inventory|warehouse/i.test(k))p='<path d="m3 7 9-4 9 4-9 4-9-4zM3 7v10l9 4 9-4V7M12 11v10"/> ';
 else if(/real estate/i.test(k))p='<path d="M3 11 12 3l9 8M5 10v11h14V10M9 21v-7h6v7"/> ';
 else if(/hospital|healthcare/i.test(k))p='<path d="M12 21s-8-4-8-11a4 4 0 0 1 8-2 4 4 0 0 1 8 2c0 7-8 11-8 11zM12 9v6m-3-3h6"/> ';
 else if(/school|education/i.test(k))p='<path d="m2 9 10-5 10 5-10 5-10-5zM6 11v5c4 3 8 3 12 0v-5"/> ';
 else if(/restaurant|food service/i.test(k))p='<path d="M7 2v8m-3-8v5a3 3 0 0 0 6 0V2m-3 8v12m10-20v20m0-20c4 3 4 8 0 10"/> ';
 else if(/food delivery|logistics|transportation/i.test(k))p='<path d="M3 6h12v12H3zM15 10h4l3 4v4h-7z"/><circle cx="7" cy="19" r="2"/><circle cx="18" cy="19" r="2"/> ';
 else if(/travel|tourism|booking|reservation/i.test(k))p='<path d="M2 16l8-5 1-8a1 1 0 0 1 2 0l1 7 6-3 2 2-7 5 1 5-2 1-3-4-6 3z"/> ';
 else if(/enterprise|corporate|hr & payroll/i.test(k))p='<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18"/> ';
 else if(/manufacturing/i.test(k))p='<path d="M3 21V9l6 4V9l6 4V5h6v16z"/> ';
 else if(/construction/i.test(k))p='<path d="M3 21h18M5 21V9l7-5 7 5v12M9 21v-6h6v6"/> ';
 else if(k.indexOf("help")>-1)p='<path d="M12 7v14"/><path d="M3 18V5a2 2 0 0 1 2-2h4a3 3 0 0 1 3 3v15a3 3 0 0 0-3-3H5a2 2 0 0 0-2 0z"/><path d="M21 18V5a2 2 0 0 0-2-2h-4a3 3 0 0 0-3 3"/>';
 else p='<circle cx="12" cy="12" r="8"/><path d="M12 8v8M8 12h8"/>';
 return ic(p);
}

function ic(p){return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>'}
function L(id,n,x,top){return '<a href="#" data-i="'+id+'" data-k="'+n.toLowerCase()+'" class="'+(top?'t':'')+(id===cur?' on':'')+'"><span class="nav-icon">'+navIcon(n)+'</span><span class="nav-label">'+n+(x?'<small class="bd">'+x+'</small>':'')+'</span></a>'}
function G(n,key,it,o){return '<details'+(o?' open':'')+(key?' data-s="'+key+'"':'')+'><summary><span class="nav-icon">'+navIcon(n)+'</span><span class="nav-label">'+n+'</span></summary><div>'+it.join("")+'</div></details>'}
function ok(n){return role!=="staff"||U[2].p.indexOf(n)>-1}
function who(){return role==="super"?["Administrator",""]:role==="admin"?[U[0].n,"Admin"]:[U[2].n,"Staff"]}
function build(){
 var h="",w=who();

 // Super Admin: preserve existing navigation, except remove Help & Support.
 if(role==="super"){
  h+='<div class="lbl">Super admin</div>'+SA.map(function(n){return L("sa:"+n,n,"",1)}).join("")+G("More","",SM.map(function(n){return L("sa:"+n,n)}));
  h+='<div class="lbl">Main</div>';
  $("ds").style.display="";
  if(ok("Dashboard"))h+=L("main:Dashboard","Dashboard","",1);
  if(role!=="staff")h+=L("main:Users","Users","",1);
  if(ok("Email"))h+=L("main:Email","Email","",1);
  var superApps=[["main:Chat","Chat"],["app:Notifications","Notifications"]]
   .concat(APPS.map(function(n){return ["app:"+n,n]}));
  h+=G("Applications","",superApps.map(function(a){return L(a[0],a[1])}));
  if(ok("Workflow & Approvals"))h+=L("main:Workflow & Approvals","Workflow & Approvals","",1);
  if(ok("Reports"))h+=L("main:Reports & exports","Reports & exports","",1);
  if(role!=="staff")h+=["Roles & permissions","Subscription & usage"].map(function(n){return L("main:"+n,n,"",1)}).join("");

  h+='<div class="lbl">Sectors</div>'+(role==="super"?SEC:[SUB]).map(function(s){
   return G(s,s,[L("sec:"+s+":Dashboard","Dashboard")].concat(
    M(s).map(function(m){return L("sec:"+s+":"+m,m)})
   ),s===openS||role!=="super")
  }).join("");

  $("sm").style.display="none";
 } else {
  // Admin and Member navigation.
  $("ds").style.display="none";
  h+='<div class="lbl">'+(role==="admin"?"Admin panel":"Member panel")+'</div>';

  h+=L("main:Dashboard","Dashboard","",1);
  if(role==="admin")h+=L("main:Users","Users","",1);
  h+=L("main:Attendance","Attendance","",1);
  h+=L("main:Email","Email","",1);
  h+=L("app:Kanban Board","Kanban Board","",1);

  // Applications is closed by default. It opens only when clicked.
  var memberApps=[
   ["main:Chat","Chat"],
   ["app:Notifications","Notifications"],
   ["app:Calendar","Calendar"],
   ["app:To Do","To Do"],
   ["app:Event","Event"],
   ["app:Files","Files"],
   ["app:Layout","Layout"]
  ];
  h+=G("Applications","",memberApps.map(function(a){
   return L(a[0],a[1]);
  }));

  h+=L("main:Workflow & Approvals","Workflow & Approvals","",1);

  // Sector label followed by direct links, not a dropdown.
  h+='<div class="lbl">'+SUB+'</div>';
  h+=M(SUB).map(function(m){
   return L("sec:"+SUB+":"+m,m,"",1);
  }).join("");

  if(role==="admin"){
   h+=L("main:Roles & permissions","Roles & Permissions","",1);
   h+=L("main:Subscription & usage","Subscription & Usage","",1);
  }

  h+=L("main:Settings","Settings","",1);
  $("sm").style.display=role==="admin"?"block":"none";
 }

 h+=L("help:Guide","Help & User Guide","",1);
 nav.innerHTML=h;
 $("pb").innerHTML='<b>'+w[0][0]+'</b><span>'+w[0]+(w[1]?'<br><small>'+w[1]+'</small>':'')+'</span>';
 $("pm").innerHTML=["Profile","Security & Privacy","App Settings","Help Guide"].map(function(i){return '<a data-t="'+i+'">'+i+'</a>'}).join("")+'<hr><a data-t="Sign Out">Sign Out</a>';
 $("qm").innerHTML=["New task","New event","New email"].concat(role==="super"?["New tenant"]:[]).concat(role==="admin"?["New user"]:[]).map(function(i){return '<a>'+i+'</a>'}).join("");
}
function ro(){var o=login==="super"?[["super","Super admin"],["admin","Admin"],["staff","Member"]]:[["admin","Admin"],["staff","Staff"]];$("rl").innerHTML=o.map(function(x){return '<option value="'+x[0]+'">'+x[1]+'</option>'}).join("");$("rl").value=role;$("ds").style.display=login==="super"?"":"none"}
function tt(h,rows){return '<table><tr><th>'+h.join('</th><th>')+'</th></tr>'+rows+'</table>'}
function tbl(h,rows){return '<div class="card">'+tt(h,rows)+'</div>'}
function tr(c,x){return '<tr'+(x||"")+'><td>'+c.join('</td><td>')+'</td></tr>'}
function pl(s){return '<span class="pill '+(s==="Active"?"ok":"pe")+'">'+s+'</span>'}
function kp(a){return '<section class="deck"><div class="kpis">'+a.map(function(k){return '<div class="k"><small>'+k[0]+'</small><b>'+k[1]+'</b></div>'}).join("")+'</div></section>'}
function SD(s){return '<div class="crumb">'+s+'</div><h1>Dashboard<span class="tag">Sample data</span></h1><div class="crumb">Connects when this sector is built.</div>'+kp(K(s).map(function(k){return [k,0]}))}
function MOD(s,m){return '<div class="crumb">'+s+'</div><h1>'+m+'</h1><div class="crumb">The sub-sections of this module appear here and connect when the sector is built.</div>'}

function HELP(){
 var heading,intro,items,steps;
 if(role==="super"){
  heading="Super Admin guide";
  intro="Your guide to managing the Netryx platform and its tenants.";
  items=[
   ["Dashboard","Review the overall platform overview and activity."],
   ["Tenants","View and manage tenant accounts and their activity."],
   ["Plans and billing","Review subscription plans, billing and usage."],
   ["Users and permissions","Manage platform users, roles and access."],
   ["Sectors","Open sector-specific modules and settings."],
   ["Settings","Configure available platform settings."]
  ];
  steps=["Start at the Dashboard to review platform activity.","Open Tenants to review tenant accounts.","Review Plans and Billing for subscription information.","Use Users and Permissions to manage platform access."];
 }else if(role==="admin"){
  heading="Admin guide";
  intro="Learn how to manage your organization and its day-to-day operations.";
  items=[
   ["Dashboard","Start with your organization's overview."],
   ["Users","Manage users in your organization."],
   ["Attendance","Open the attendance section."],
   ["Applications","Find Chat, Notifications, Calendar, To Do, Event, Files and Layout."],
   ["Kanban Board","View and organize work using the board."],
   ["Workflow and approvals","Review available workflows and approval items."],
   ["Sector modules","Use the modules available for your organization's sector."],
   ["Settings","Review organization settings, roles and subscription usage."]
  ];
  steps=["Start at your Dashboard for an overview.","Open Users to manage organization members.","Use Applications to access your available work tools.","Check Workflow and Approvals for pending items."];
 }else{
  heading="Member guide";
  intro="Find the tools you need to manage your assigned day-to-day work.";
  items=[
   ["Dashboard","View your workspace overview."],
   ["Attendance","Open the attendance section."],
   ["Email and Chat","Access your communication tools."],
   ["Applications","Find Notifications, Calendar, To Do, Event, Files and Layout."],
   ["Kanban Board","View and organize your tasks."],
   ["Workflow and approvals","Follow the workflows and approvals available to you."],
   ["Sector modules","Open the modules available to your role."]
  ];
  steps=["Open your Dashboard to see your workspace.","Check Attendance when needed.","Use Email, Chat and Applications to work with your tools.","Review your Kanban Board and assigned workflow items."];
 }

 return '<style>'+
 '#hg{color:var(--ink);--hg-orange:#f47721}'+
 '#hg .hg-hero{background:linear-gradient(120deg,#211b18,#3a2418);color:#fff;border-radius:16px;padding:25px;margin:12px 0 18px;box-shadow:0 5px 18px rgba(0,0,0,.12)}'+
 '#hg .hg-hero h2{color:#fff;margin:0 0 8px;font-size:23px}'+
 '#hg .hg-hero p{color:#f4e9e2;margin:0;line-height:1.6}'+
 '#hg .hg-search{width:100%;box-sizing:border-box;padding:13px 15px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);font-size:14px;margin:8px 0 18px;transition:border-color .2s,box-shadow .2s}'+
 '#hg .hg-search::placeholder{color:var(--mute)}'+
 '#hg .hg-search:focus{outline:none;border-color:#f47721;box-shadow:0 0 0 3px rgba(244,119,33,.16)}'+
 '#hg .hg-section{font-size:18px;margin:22px 0 12px;color:var(--ink)}'+
 '#hg .hg-steps,#hg .hg-topics{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}'+
 '#hg .hg-step,#hg .hg-topic{background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:16px;transition:transform .2s ease,border-color .2s ease,box-shadow .2s ease}'+
 '#hg .hg-step:hover,#hg .hg-topic:hover{transform:translateY(-4px);border-color:#f47721;box-shadow:0 7px 20px rgba(244,119,33,.14)}'+
 '#hg .hg-step b{display:block;margin-bottom:7px;color:var(--ink)}'+
 '#hg .hg-number{display:inline-flex;align-items:center;justify-content:center;width:27px;height:27px;border-radius:50%;background:rgba(244,119,33,.16);color:#f47721;font-weight:700;margin-bottom:10px}'+
 '#hg .hg-topic h3{font-size:15px;margin:0 0 7px;color:var(--ink)}'+
 '#hg .hg-topic p{font-size:13px;line-height:1.55;color:var(--mute);margin:0}'+
 '#hg .hg-faq details{border:1px solid var(--line);border-radius:10px;padding:13px 15px;margin:9px 0;background:var(--card);color:var(--ink);transition:border-color .2s ease,box-shadow .2s ease}'+
 '#hg .hg-faq details:hover{border-color:#f47721;box-shadow:0 4px 14px rgba(244,119,33,.12)}'+
 '#hg .hg-faq summary{cursor:pointer;font-weight:600;color:var(--ink);transition:color .2s}'+
 '#hg .hg-faq summary:hover{color:#f47721}'+
 '#hg .hg-faq details p{font-size:13px;line-height:1.6;margin:10px 0 0;color:var(--mute)}'+
 '#hg .hg-note{border-left:4px solid #f47721;padding:12px 15px;background:var(--card);color:var(--ink);border-radius:8px;line-height:1.6;font-size:13px}'+
 '#hg .hg-empty{display:none;padding:14px;color:var(--mute)}'+
 '@media(prefers-reduced-motion:reduce){[id="hg"] *{transition:none!important;transform:none!important}}'+
 '</style>'+
 '<div id="hg">'+
 '<div class="crumb">Netryx / Help Center</div><h1>Help & User Guide</h1>'+
 '<div class="hg-hero"><h2>Welcome to Netryx</h2><p>'+intro+' Follow the quick-start steps or search the guide below to find the section you need.</p></div>'+
 '<h2 class="hg-section">Get started</h2><div class="hg-steps">'+
 steps.map(function(x,i){return '<div class="hg-step"><span class="hg-number">'+(i+1)+'</span><b>'+x+'</b><span style="font-size:12px;color:var(--text-muted,#777)">A simple first step in your workspace.</span></div>'}).join('')+
 '</div>'+
 '<h2 class="hg-section">Find a feature</h2><p style="font-size:13px;color:var(--text-muted,#777)">'+heading+' · Search the topics below to find what you need.</p>'+
 '<input class="hg-search" type="search" placeholder="Search topics, e.g. users, dashboard, billing..." oninput="filterHelpGuide(this.value)">'+
 '<div class="hg-topics">'+
 items.map(function(x){return '<div class="hg-topic" data-help="'+(x[0]+' '+x[1]).toLowerCase()+'"><h3>'+x[0]+'</h3><p>'+x[1]+'</p></div>'}).join('')+
 '</div><div id="hg-empty" class="hg-empty">No matching topics found. Try another search.</div>'+
 '<h2 class="hg-section">Frequently asked questions</h2><div class="hg-faq">'+
 '<details><summary>Why can’t I see a particular feature?</summary><p>Available features depend on your role, permissions, tenant configuration and subscription plan. Contact your organization administrator if you think you should have access.</p></details>'+
 '<details><summary>Why does a screen say it is not connected yet?</summary><p>Some Netryx screens may still be under development. A screen’s presence in the menu does not necessarily mean its functionality is active.</p></details>'+
 '<details><summary>Who should I contact for access or account changes?</summary><p>Members should contact their organization Admin. Admins should use the appropriate platform support channel for platform-level assistance.</p></details>'+
 '<details><summary>How do I find something quickly?</summary><p>Use the search box in this guide and enter a feature name or keyword.</p></details>'+
 '</div>'+
 '<h2 class="hg-section">Helpful reminder</h2><div class="hg-note">What you can view or use depends on your role, permissions, tenant configuration and subscription plan. If you cannot access a feature you need, contact the appropriate administrator.</div>'+
 '</div>';
}

function filterHelpGuide(value){
 var root=document.getElementById("hg");
 if(!root)return;
 var query=String(value||"").toLowerCase().trim();
 var cards=root.querySelectorAll(".hg-topic");
 var shown=0;
 cards.forEach(function(card){
  var match=!query||(card.getAttribute("data-help")||"").indexOf(query)!==-1;
  card.style.display=match?"":"none";
  if(match)shown++;
 });
 var empty=root.querySelector("#hg-empty");
 if(empty)empty.style.display=shown?"none":"block";
}

function GEN(n){return '<div class="crumb">Netryx</div><h1>'+n+'</h1><div class="crumb">'+(n==="Chat"?"Chat is an add-on for Medium plans and above.":"This screen connects later.")+'</div>'}


var chatSelectedEmployee=null;
var chatCurrentRoom=null;
var chatRefreshTimer=null;
var chatSending=false;

function chatEsc(value){
 return String(value==null?"":value).replace(/[&<>"']/g,function(c){
  return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
 });
}

function chatStopRefresh(){
 if(chatRefreshTimer){
  clearInterval(chatRefreshTimer);
  chatRefreshTimer=null;
 }
}

function chatRequest(method,args,isPost){
 var url="/api/method/netryx.messaging_api."+method;
 var options={
  method:isPost?"POST":"GET",
  credentials:"same-origin",
  cache:"no-store"
 };

 if(isPost){
  options.headers={
   "Content-Type":"application/json",
   "X-Frappe-CSRF-Token":frappe.csrf_token
  };
  options.body=JSON.stringify(args||{});
 }else{
  url+="?"+new URLSearchParams(args||{}).toString();
 }

 return fetch(url,options).then(function(response){
  return response.json().then(function(data){
   if(!response.ok||data.exc||data.exception){
    throw new Error("Chat request failed ("+response.status+").");
   }
   return data.message;
  });
 });
}

function tenantRequest(method,args,isPost){
 var url="/api/method/netryx.super_admin_api."+method;
 var options={
  method:isPost?"POST":"GET",
  credentials:"same-origin",
  cache:"no-store"
 };

 if(isPost){
  options.headers={
   "Content-Type":"application/json",
   "X-Frappe-CSRF-Token":frappe.csrf_token
  };
  options.body=JSON.stringify(args||{});
 }else{
  url+="?"+new URLSearchParams(args||{}).toString();
 }

 return fetch(url,options).then(function(response){
  return response.json().then(function(data){
   if(!response.ok||data.exc||data.exception){
    throw new Error("Tenant request failed ("+response.status+").");
   }
   return data.message;
  });
 });
}

function loadTenantData(){
 return Promise.all([
  tenantRequest("list_tenants",{limit_page_length:100},false),
  tenantRequest("list_plans",{},false)
 ]).then(function(results){
  var tenantResult=results[0];
  var planResult=results[1];

  if(!tenantResult.success||!planResult.success){
   throw new Error("Could not load tenant or plan data.");
  }

  TENANT_PLANS=planResult.data||[];

  T=(tenantResult.data||[]).map(function(row,index){
   return {
    id:row.name,
    n:row.tenant_name,
    d:row.subdomain+".netryx.app",
    p:row.plan,
    s:(row.sectors||[])
      .filter(function(sector){return Number(sector.enabled)===1;})
      .map(function(sector){return sector.sector_name;})
      .join(", ")||"—",
    u:[row.active_users,row.user_limit],
    g:[row.used_storage_gb,row.storage_limit_gb],
    a:row.admin_name,
    e:row.admin_email,
    x:row.expiry_date||"",
    st:row.status,
    c:tenantResult.data.length-index
   };
  });

  seq=T.length;
 });
}


function CHAT(){
 return '<div class="chat-top"><div><div class="crumb">Netryx workspace</div><h1>Chat</h1><div class="crumb">Connect with employees in your company.</div></div><span class="tag">Company directory</span></div>'+
 '<div class="chat-layout">'+
 '<section class="chat-directory">'+
 '<div class="chat-directory-head"><h3>Employees</h3><input id="chat-search" class="chat-search" type="search" placeholder="Search by name or email..." autocomplete="off"></div>'+
 '<div id="chat-employee-list" class="chat-employee-list"><div class="chat-status">Loading employees...</div></div>'+
 '</section>'+
 '<section class="chat-conversation" id="chat-conversation"><div class="chat-empty"><div class="chat-empty-icon">✉</div><strong>Your conversations</strong><span>Select an employee to view their chat.</span></div></section>'+
 '</div>';
}

function renderChatEmployees(employees){
 var list=$("chat-employee-list");
 if(!list)return;

 if(!employees.length){
  list.innerHTML='<div class="chat-status">No other employees yet.<br>Employees added by your company admin will appear here.</div>';
  return;
 }

 list.innerHTML=employees.map(function(employee){
  var name=employee.full_name||employee.email;
  var initials=name.split(/\s+/).slice(0,2).map(function(x){return x.charAt(0)}).join("").toUpperCase();
  var avatar=employee.user_image
   ? '<img src="'+chatEsc(employee.user_image)+'" alt="">'
   : chatEsc(initials);

  return '<button type="button" class="chat-person'+
   (chatSelectedEmployee&&chatSelectedEmployee.email===employee.email?' active':'')+
   '" data-chat-email="'+chatEsc(employee.email)+'" data-chat-name="'+chatEsc(name)+'" data-chat-image="'+chatEsc(employee.user_image||"")+'">'+
   '<span class="chat-avatar">'+avatar+'</span>'+
   '<span class="chat-person-info"><strong>'+chatEsc(name)+'</strong><small>'+chatEsc(employee.email)+'</small></span>'+
   '</button>';
 }).join("");

 [].forEach.call(list.querySelectorAll(".chat-person"),function(button){
  button.onclick=function(){
   chatStopRefresh();
   chatCurrentRoom=null;
   chatSelectedEmployee={
    email:button.getAttribute("data-chat-email"),
    name:button.getAttribute("data-chat-name"),
    image:button.getAttribute("data-chat-image")
   };
   renderChatEmployees(employees);
   renderChatSelection();
  };
 });
}

function renderChatSelection(){
 var panel=$("chat-conversation");
 if(!panel||!chatSelectedEmployee)return;

 var employee=chatSelectedEmployee;
 var initials=employee.name.split(/\s+/).slice(0,2).map(function(x){return x.charAt(0)}).join("").toUpperCase();
 var avatar=employee.image
  ? '<img src="'+chatEsc(employee.image)+'" alt="">'
  : chatEsc(initials);

 panel.innerHTML=
  '<div class="chat-conversation-head"><span class="chat-avatar">'+avatar+'</span>'+
  '<div><strong>'+chatEsc(employee.name)+'</strong><small>'+chatEsc(employee.email)+'</small></div></div>'+
  '<div class="chat-messages" id="chat-messages"><div class="chat-message-status">Opening private conversation...</div></div>'+
  '<form class="chat-composer" id="chat-composer">'+
  '<textarea id="chat-message-input" maxlength="4000" placeholder="Type a message..." required></textarea>'+
  '<button class="chat-send" id="chat-send" type="submit">Send</button></form>';

 var chatForm=$("chat-composer");
 if(chatForm)chatForm.onsubmit=chatSendMessage;

 chatRequest("start_direct_chat",{target_user:employee.email},true)
 .then(function(result){
  if(!chatSelectedEmployee||chatSelectedEmployee.email!==employee.email||cur!=="main:Chat")return;
  chatCurrentRoom=result.room;
  chatLoadMessages();
  chatRefreshTimer=setInterval(function(){
   if(cur!=="main:Chat"){
    chatStopRefresh();
    return;
   }
   chatLoadMessages();
  },3000);
  var form=$("chat-composer");
  if(form)form.onsubmit=chatSendMessage;
 })
 .catch(function(error){
  var messages=$("chat-messages");
  if(messages)messages.innerHTML='<div class="chat-message-status">Unable to open this conversation. '+chatEsc(error.message)+'</div>';
  console.error("Netryx Chat:",error);
 });
}

function chatLoadMessages(){
 if(!chatCurrentRoom||cur!=="main:Chat")return Promise.resolve();

 var room=chatCurrentRoom;
 return chatRequest("get_messages",{room:room,limit:100},false)
 .then(function(messages){
  if(room!==chatCurrentRoom||cur!=="main:Chat")return;
  var area=$("chat-messages");
  if(!area)return;

  var wasNearBottom=area.scrollHeight-area.scrollTop-area.clientHeight<90;

  if(!messages||!messages.length){
   area.innerHTML='<div class="chat-message-status">No messages yet. Say hello!</div>';
  }else{
   area.innerHTML=messages.map(function(message){
    var time="";
    if(message.sent_at){
     var date=new Date(message.sent_at);
     if(!isNaN(date.getTime()))time=date.toLocaleString();
    }
    return '<div class="chat-message'+(message.is_mine?' mine':'')+'" style="white-space:pre-wrap">'+
     chatEsc(message.content)+
     '<small>'+chatEsc(message.is_mine?'You':message.sender_name)+' · '+chatEsc(time)+'</small></div>';
   }).join("");
  }

  if(wasNearBottom)area.scrollTop=area.scrollHeight;
  chatRequest("mark_read",{room:room},true).catch(function(error){
   console.warn("Netryx Chat read status:",error);
  });
 })
 .catch(function(error){
  console.error("Netryx Chat messages:",error);
  var area=$("chat-messages");
  if(area&&!area.children.length){
   area.innerHTML='<div class="chat-message-status">Unable to load messages. Please try again.</div>';
  }
 });
}

function chatSendMessage(event){
 if(event)event.preventDefault();
 if(chatSending||!chatCurrentRoom)return;

 var input=$("chat-message-input");
 var button=$("chat-send");
 if(!input)return;

 var content=input.value.trim();
 if(!content)return;

 chatSending=true;
 if(button)button.disabled=true;

 chatRequest("send_message",{room:chatCurrentRoom,content:content},true)
 .then(function(){
  input.value="";
  return chatLoadMessages();
 })
 .catch(function(error){
  alert("Message could not be sent: "+error.message);
 })
 .finally(function(){
  chatSending=false;
  if(button)button.disabled=false;
  if(input)input.focus();
 });
}

function loadChatEmployees(search){
 var list=$("chat-employee-list");
 if(!list)return;

 list.innerHTML='<div class="chat-status">Loading employees...</div>';

 var url="/api/method/netryx.chat_api.search_employees?limit=50&search="+encodeURIComponent(search||"");

 fetch(url,{method:"GET",credentials:"same-origin",cache:"no-store"})
 .then(function(response){
  if(!response.ok)throw new Error("Employee directory request failed ("+response.status+")");
  return response.json();
 })
 .then(function(data){
  if(cur!=="main:Chat")return;
  renderChatEmployees(data.message||[]);
 })
 .catch(function(error){
  if(cur!=="main:Chat")return;
  var target=$("chat-employee-list");
  if(target)target.innerHTML='<div class="chat-status">Unable to load employees.<br>Please refresh the page and try again.</div>';
  console.error("Netryx Chat:",error);
 });
}

function initChat(){
 chatStopRefresh();
 chatSelectedEmployee=null;
 chatCurrentRoom=null;
 chatSending=false;

 var search=$("chat-search");
 if(!search)return;

 var timer=null;
 search.oninput=function(){
  clearTimeout(timer);
  timer=setTimeout(function(){
   loadChatEmployees(search.value.trim());
  },250);
 };

 loadChatEmployees("");
}

function pct(a,b){return b?Math.round(a/b*100):0}
function ord(k){var c=function(x,y){return T[y].c-T[x].c},f={new:c,old:function(x,y){return T[x].c-T[y].c},az:function(x,y){return T[x].n.localeCompare(T[y].n)},za:function(x,y){return T[y].n.localeCompare(T[x].n)},exp:function(x,y){return (T[x].x||"9999").localeCompare(T[y].x||"9999")},st:function(x,y){return T[x].st.localeCompare(T[y].st)}};return T.map(function(t,i){return i}).sort(f[k])}
function flt(){var v=tq.toLowerCase();[].forEach.call($("pg").querySelectorAll("tr[data-i]"),function(r){r.style.display=(r.textContent.toLowerCase().indexOf(v)>-1&&(!tstatus||r.dataset.status===tstatus))?"":"none"})}
function SAD(){
 var totalUsers=0,totalStorage=0,totalLimit=0;

 T.forEach(function(t){
  totalUsers+=Number(t.u[0])||0;
  totalStorage+=Number(t.g[0])||0;
  totalLimit+=Number(t.g[1])||0;
 });

 var active=T.filter(function(t){return t.st==="Active"}).length;
 var pending=T.filter(function(t){return t.st==="Pending"}).length;
 var suspended=T.filter(function(t){return t.st==="Suspended"}).length;

 var storagePct=totalLimit?Math.round(totalStorage/totalLimit*100):0;
 var storageBarPct=Math.min(100,storagePct);
 var available=Math.max(0,totalLimit-totalStorage);
 var overLimit=Math.max(0,totalStorage-totalLimit);

 var plans=Object.keys(PL);
 var colors=["#FD7004","#292929","#F5A623","#9CA3AF","#D97706"];
 var angle=0;
 var segments=[];
 var legend=[];

 plans.forEach(function(p,i){
  var count=T.filter(function(t){return t.p===p}).length;
  var percent=T.length?count/T.length*100:0;
  var next=angle+percent*3.6;
  var color=colors[i%colors.length];

  if(count>0){
   segments.push(color+" "+angle+"deg "+next+"deg");
  }

  legend.push(
   '<div class="sa-legend-item">'+
    '<span class="sa-legend-dot" style="background:'+color+'"></span>'+
    '<span class="sa-legend-name">'+p+'</span>'+
    '<b>'+count+'</b>'+
    '<small>'+Math.round(percent)+'%</small>'+
   '</div>'
  );

  angle=next;
 });

 var donutBackground=segments.length
  ? "conic-gradient("+segments.join(",")+")"
  : "conic-gradient(var(--deck) 0deg 360deg)";

 var recent=ord("new").slice(0,3).map(function(i){
  var t=T[i];
  return tr([t.n,t.p,pl(t.st)]);
 }).join("");

 var alerts=[];

 if(pending){
  alerts.push(
   '<div class="sa-alert">'+
    '<span class="sa-alert-icon">!</span>'+
    '<div><b>'+pending+' pending approval'+(pending===1?'':'s')+'</b>'+
    '<small>Tenants waiting for activation</small></div>'+
    '<button class="btn" id="saPending">Review</button>'+
   '</div>'
  );
 }

 if(suspended){
  alerts.push(
   '<div class="sa-alert">'+
    '<span class="sa-alert-icon">!</span>'+
    '<div><b>'+suspended+' suspended tenant'+(suspended===1?'':'s')+'</b>'+
    '<small>Check their account status</small></div>'+
   '</div>'
  );
 }

 if(!alerts.length){
  alerts.push('<div class="sa-empty">Everything looks good. No pending actions.</div>');
 }

 var cards=[
  ["Total Tenants",T.length,"T"],
  ["Active Tenants",active,"✓"],
  ["Total Users",totalUsers,"U"],
  ["Monthly Revenue","—","$","Billing data not connected"]
 ];

 return '<div class="crumb">Super admin / Platform</div>'+

 '<div class="sa-heading">'+
  '<div><h1>Platform Overview <span class="tag">Super Admin</span></h1>'+
  '<div class="crumb">Your platform at a glance.</div></div>'+
  '<span class="sa-sample">Sample data</span>'+
 '</div>'+

 '<div class="sa-kpis">'+cards.map(function(c){
  return '<div class="sa-kpi">'+
   '<div class="sa-kpi-top"><small>'+c[0]+'</small>'+
   '<span class="sa-kpi-icon">'+c[2]+'</span></div>'+
   '<b>'+c[1]+'</b>'+
   (c[3] ? '<small class="sa-kpi-note">'+c[3]+'</small>' : '')+
  '</div>';
 }).join("")+'</div>'+

 '<div class="sa-grid">'+

 '<section class="card sa-panel">'+
  '<div class="hd"><h3>Subscriptions</h3>'+
  '<span class="crumb">Plan distribution</span></div>'+
  '<div class="sa-donut-layout">'+
   '<div class="sa-donut" style="background:'+donutBackground+'">'+
    '<div class="sa-donut-hole">'+
     '<b>'+T.length+'</b><small>Total tenants</small>'+
    '</div>'+
   '</div>'+
   '<div class="sa-legend">'+legend.join("")+'</div>'+
  '</div>'+
 '</section>'+

 '<section class="card sa-panel">'+
  '<div class="hd"><h3>Storage Usage</h3>'+
  '<span class="crumb">Platform capacity</span></div>'+
  '<div class="sa-storage-number">'+
   '<b>'+totalStorage.toFixed(1)+' GB</b>'+
   '<span>used out of '+totalLimit.toFixed(1)+' GB</span>'+
  '</div>'+
  '<div class="sa-track sa-storage-track">'+
   '<div class="sa-fill" style="width:'+storageBarPct+'%"></div>'+
  '</div>'+
  '<div class="sa-storage-meta">'+
   '<span>'+storagePct+'% used</span>'+
   '<span>'+available.toFixed(1)+' GB available</span>'+
  '</div>'+
  (overLimit>0
   ? '<div class="sa-storage-warning">Storage exceeds allocation by '+overLimit.toFixed(1)+' GB.</div>'
   : '')+
  (!totalLimit
   ? '<div class="sa-storage-warning">No storage allocation configured.</div>'
   : '')+
 '</section>'+

 '<section class="card sa-panel sa-support-panel">'+
  '<div class="hd"><h3>Recent Tenants</h3>'+
  '<button class="btn" id="va">View All</button></div>'+
  '<div class="sa-table-wrap">'+
   tt(["Business","Plan","Status"],recent)+
  '</div>'+
 '</section>'+

 '<section class="card sa-panel sa-support-panel">'+
  '<div class="hd"><h3>Needs Attention</h3>'+
  '<span class="crumb">'+(pending+suspended)+' items</span></div>'+
  '<div class="sa-alert-list">'+alerts.join("")+'</div>'+
 '</section>'+

 '</div>';
}
function TEN(){
 var visible=ord(tsort).filter(function(i){
  return T[i].n!=="EduNext Academy"&&T[i].n!=="FinPro Solutions";
 });
 var total=visible.length;
 var active=visible.filter(function(i){return T[i].st==="Active"}).length;
 var pending=visible.filter(function(i){return T[i].st==="Pending"}).length;
 var suspended=visible.filter(function(i){return T[i].st==="Suspended"}).length;
 return '<div class="crumb">Super admin</div>'+
 '<h1>Tenants</h1>'+
 '<div class="tenant-stat-grid">'+
 '<div class="tenant-stat" data-status-filter="" title="Double-click to show all tenants" style="cursor:pointer"><div class="tenant-stat-label">Total Tenants</div><div class="tenant-stat-value">'+total+'</div></div>'+
 '<div class="tenant-stat" data-status-filter="Active" title="Double-click to show Active tenants" style="cursor:pointer"><div class="tenant-stat-label">Active</div><div class="tenant-stat-value">'+active+'</div></div>'+
 '<div class="tenant-stat" data-status-filter="Pending" title="Double-click to show Pending tenants" style="cursor:pointer"><div class="tenant-stat-label">Pending</div><div class="tenant-stat-value">'+pending+'</div></div>'+
 '<div class="tenant-stat" data-status-filter="Suspended" title="Double-click to show Suspended tenants" style="cursor:pointer"><div class="tenant-stat-label">Suspended</div><div class="tenant-stat-value">'+suspended+'</div></div>'+
 '</div>'+
 '<div class="tenant-directory-head"><h2 style="margin:0">Tenant Directory</h2>'+
 '<button class="btn pri" id="ad">+ Add tenant</button></div>'+
 '<div class="tenant-toolbar">'+
 '<input class="in" id="ts" placeholder="Search tenants..." value="'+tq.replace(/"/g,"&quot;")+'" style="max-width:320px;margin:0">'+
 '<select class="btn" id="so">'+SO.map(function(o){return '<option value="'+o[0]+'"'+(o[0]===tsort?' selected':'')+'>'+o[1]+'</option>'}).join("")+'</select>'+
 '</div>'+
 '<div class="tenant-table">'+
 tbl(["Business","Plan","Sector","Users","Storage","Status"],visible.map(function(i){
  var t=T[i];
  return tr([t.n,t.p,t.s,t.u[0]+" of "+t.u[1],t.g[0]+" of "+t.g[1]+" GB",pl(t.st)],' data-i="'+i+'" data-status="'+t.st+'" style="cursor:pointer"')
 }).join(""))+
 '</div>';
}

var editingPlanName = null;
var addingNewPlan = false;

function planMoney(v){
 return v==null ? "Custom" : "₹"+Number(v).toLocaleString("en-IN");
}

function PLN(){
 var names=Object.keys(PLAN_CONFIG);

 var rows=names.map(function(name){
  var p=PLAN_CONFIG[name];
  var editing=editingPlanName===name;

  var row='<tr>'+
   '<td><b>'+name+'</b><div class="crumb">'+(p.active?"Active":"Inactive")+'</div></td>'+
   '<td>'+p.description+'</td>'+
   '<td>'+p.users+'</td>'+
   '<td>'+p.storage+(p.storage==="Custom"?"":" GB")+'</td>'+
   '<td>'+p.sectors+'</td>'+
   '<td>'+(p.chat?"Included":"Not included")+'</td>'+
   '<td>'+planMoney(p.monthly)+'</td>'+
   '<td>'+planMoney(p.quarterly)+'</td>'+
   '<td>'+planMoney(p.halfYearly)+'</td>'+
   '<td>'+planMoney(p.yearly)+'</td>'+
   '<td><button class="btn" data-plan-action="edit" data-plan="'+name+'">Edit</button></td>'+
   '</tr>';

  if(editing)row+=planEditorRow(name,p);
  return row;
 }).join("");

 var addRow=addingNewPlan?planEditorRow("",{
  description:"",users:3,storage:2,sectors:1,chat:false,
  monthly:299,quarterly:852,halfYearly:1615,yearly:3050,active:true
 }):"";

 var addons=PLAN_ADDONS.map(function(a,i){
  return '<tr>'+
   '<td><b>'+a.name+'</b></td>'+
   '<td>'+a.unit+'</td>'+
   '<td>'+planMoney(a.price)+'</td>'+
   '<td>'+a.availability+'</td>'+
   '<td><button class="btn" data-addon-action="edit" data-addon="'+i+'">Edit</button> '+
   '<button class="btn" data-addon-action="delete" data-addon="'+i+'">Delete</button></td>'+
   '</tr>';
 }).join("");

 return '<div class="crumb">Super Admin</div>'+
  '<h1>Plans</h1>'+
  '<p class="crumb">Manage plan features, limits and subscription pricing.</p>'+
  '<div class="plans-toolbar"><span class="crumb">'+names.length+' subscription plans</span>'+
  '<button class="btn pri" data-plan-action="add">+ Add New Plan</button></div>'+
  '<section class="card plans-section">'+
   '<h3>Subscription Plans</h3>'+
   '<p class="crumb">Each plan and its billing prices are managed in one place.</p>'+
   '<div style="overflow-x:auto"><table class="plans-table"><thead><tr>'+
    '<th>Plan</th><th>Description</th><th>Users</th><th>Storage</th>'+
    '<th>Sectors</th><th>Chat</th><th>1 Month</th><th>3 Months</th>'+
    '<th>6 Months</th><th>12 Months</th><th>Action</th>'+
   '</tr></thead><tbody>'+rows+addRow+'</tbody></table></div>'+
  '</section>'+
  '<section class="card plans-section">'+
   '<div class="plans-toolbar"><div><h3>Available Add-ons</h3>'+
   '<p class="crumb">Optional features and extra resources for tenants.</p></div>'+
   '<button class="btn pri" data-addon-action="add">+ Add New Add-on</button></div>'+
   '<div style="overflow-x:auto"><table class="plans-table"><thead><tr>'+
    '<th>Add-on</th><th>Unit</th><th>Price</th><th>Available for</th><th>Actions</th>'+
   '</tr></thead><tbody>'+addons+'</tbody></table></div>'+
  '</section>';
}

function planEditorRow(name,p){
 var isNew=!name;
 return '<tr><td colspan="11"><div style="padding:16px;border:1px solid #FD7004;border-radius:12px">'+
 '<h3>'+(isNew?"Add New Plan":"Edit "+name)+'</h3>'+
 '<div class="g2">'+
 '<label>Plan name<input class="in" id="pe_name" value="'+name+'" '+(isNew?"":"readonly")+'></label>'+
 '<label>Description<input class="in" id="pe_desc" value="'+p.description+'"></label>'+
 '<label>User limit<input class="in" id="pe_users" value="'+p.users+'"></label>'+
 '<label>Storage limit (GB)<input class="in" id="pe_storage" value="'+p.storage+'"></label>'+
 '<label>Sector limit<input class="in" id="pe_sectors" value="'+p.sectors+'"></label>'+
 '<label>Chat<select class="in" id="pe_chat"><option value="false" '+(!p.chat?"selected":"")+'>Not included</option><option value="true" '+(p.chat?"selected":"")+'>Included</option></select></label>'+
 '<label>1 Month price<input class="in" type="number" id="pe_monthly" value="'+(p.monthly??"")+'"></label>'+
 '<label>3 Months price<input class="in" type="number" id="pe_quarterly" value="'+(p.quarterly??"")+'"></label>'+
 '<label>6 Months price<input class="in" type="number" id="pe_halfYearly" value="'+(p.halfYearly??"")+'"></label>'+
 '<label>12 Months price<input class="in" type="number" id="pe_yearly" value="'+(p.yearly??"")+'"></label>'+
 '<label>Status<select class="in" id="pe_active"><option value="true" '+(p.active?"selected":"")+'>Active</option><option value="false" '+(!p.active?"selected":"")+'>Inactive</option></select></label>'+
 '</div><br>'+
 '<button class="btn pri" data-plan-action="'+(isNew?"save-new":"save")+'">Save Plan</button> '+
 (!isNew?
 '<button class="btn" style="background:#dc2626;color:white;border-color:#dc2626" data-plan-action="delete" data-plan="'+name+'">Delete Plan</button> '
 :"")+
 '<button class="btn" data-plan-action="cancel">Cancel</button>'+
 '</div></td></tr>';
}
function PCK(){
 var cards=SEC.map(function(name){
  var modules=M(name);
  var tenantCount=T.filter(function(t){return t.s===name}).length;

  return '<article class="sector-pack-card">'+
   '<div class="sector-pack-top">'+
    '<h3>'+name+'</h3>'+
    '<span class="sector-pack-count">'+(modules.length+1)+' modules</span>'+
   '</div>'+
   '<div class="sector-pack-modules">'+
    modules.map(function(module){
     return '<span class="sector-module-chip">'+module+'</span>';
    }).join('')+
   '</div>'+
   '<div class="sector-pack-footer">'+
    '<span>'+tenantCount+' '+(tenantCount===1?'tenant':'tenants')+' using this</span>'+
   '</div>'+
  '</article>';
 }).join("");

 return '<div class="crumb">Super admin / Platform</div>'+
  '<h1>Sector packs</h1>'+
  '<p class="crumb">Explore sector modules and tenant usage across Netryx.</p>'+
  '<div class="sector-pack-grid">'+cards+'</div>';
}
function USE(){
 function usageCell(used,limit,isStorage){
  var percent=pct(used,limit);
  var width=Math.max(0,Math.min(100,percent));
  var warning=percent>85;
  var usedText=Number(used||0).toLocaleString("en-IN",{maximumFractionDigits:2});
  var limitText=Number(limit||0).toLocaleString("en-IN",{maximumFractionDigits:2});

  return '<div class="usage-value">'+
   '<div class="usage-meter"><span class="'+(warning?"danger":"normal")+'" style="width:'+width+'%"></span></div>'+
   '<span>'+usedText+' of '+limitText+(isStorage?" GB":"")+'</span>'+
  '</div>';
 }

 var rows=T.map(function(t){
  return '<tr>'+
   '<td class="usage-tenant"><b>'+billEsc(t.n)+'</b></td>'+
   '<td>'+usageCell(t.u[0],t.u[1],false)+'</td>'+
   '<td>'+usageCell(t.g[0],t.g[1],true)+'</td>'+
  '</tr>';
 }).join("");

 return '<div class="crumb">Super admin / Platform</div>'+
  '<h1>Usage and storage</h1>'+
  '<p class="crumb">Monitor tenant users and storage against their plan limits. Red indicates usage above 85%.</p>'+
  '<section class="usage-panel">'+
   '<div class="usage-table-wrap"><table class="usage-table">'+
    '<thead><tr><th>Tenant</th><th>Users</th><th>Storage in GB</th></tr></thead>'+
    '<tbody>'+(rows||'<tr><td colspan="3" class="usage-no-data">No tenant records available.</td></tr>')+'</tbody>'+
   '</table></div>'+
  '</section>';
}
function SUBS(){return '<div class="crumb">Main</div><h1>Subscription & usage</h1>'+tbl(["Item","Used","Limit"],[["Plan","Medium",""],["Users",U.length,LIM],["Storage","0.6 GB","5 GB"]].map(function(r){return tr(r)}).join(""))+'<p style="margin-top:12px"><button class="btn pri" id="upg">Upgrade plan</button></p>'}
function USR(){return '<div class="crumb">Main</div><h1>Users</h1><p style="margin:10px 0"><button class="btn pri" id="au">+ Add user</button> <span class="crumb">'+U.length+' of '+LIM+' users used (admin included)</span></p>'+tbl(["Name","Role","Email","Designation","Panels"],U.map(function(u){return tr([u.n,u.r,u.e,u.ds,u.p.join(", ")])}).join(""))}
function WF(){return '<div class="crumb">Main</div><h1>Workflow & Approvals</h1>'+tbl(["ID","Module","Name","Status"],[["WFL0004","Finance","Expense Approval"],["WFL0003","Purchase","Purchase Order Approval"],["WFL0002","HR","Leave Request Approval"],["WFL0001","Sales","Discount Approval"]].map(function(r){return tr(r.concat([pl("Active")]))}).join(""))}


// Netryx Settings: separate platform and tenant configurations.
// Persistence and secure account actions require backend integration.
var platformSettings = {
 name:"Netryx", displayName:"Netryx ERP",
 description:"A unified business management platform.",
 legalName:"", email:"", phone:"", website:"", address:"",
 logo:"", favicon:"", primary:"#FD7004", secondary:"#171717",
 theme:"Light", loginBranding:"Enabled", whiteLabel:"Disabled",
 currency:"INR", dateFormat:"DD/MM/YYYY", timeFormat:"12-hour",
 timezone:"Asia/Kolkata", emailAlerts:true, systemAlerts:true,
 securityAlerts:true, sessionTimeout:"30", passwordExpiry:"90",
 maintenanceMode:"Disabled"
};

var tenantSettings = {
 name:T.length?T[0].n:"", displayName:T.length?T[0].n:"",
 description:"", legalName:"", email:"", phone:"", website:"",
 address:"", logo:"", favicon:"", primary:"#FD7004",
 secondary:"#171717", theme:"Light", loginBranding:"Enabled",
 currency:"INR", dateFormat:"DD/MM/YYYY", timeFormat:"12-hour",
 timezone:"Asia/Kolkata", emailAlerts:true, systemAlerts:true,
 securityAlerts:true, sessionTimeout:"30", passwordExpiry:"90"
};

var settingsDraft = null;

function settingEsc(v){
 return String(v==null?"":v).replace(/[&<>"']/g,function(c){
  return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
 });
}

function settingSelect(id,label,options,current){
 return '<label>'+label+'<select class="in" id="'+id+'">'+
 options.map(function(o){
  return '<option value="'+settingEsc(o[0])+'"'+
   (o[0]===current?' selected':'')+'>'+settingEsc(o[1])+'</option>';
 }).join("")+'</select></label>';
}


// Dedicated Netryx Super Admin Settings UI.
var superSettingsLoaded = false;
var superSettingsLoading = false;
var superSettingsSection = "";

function SET_SUPER(){
 return '<div style="max-width:720px;margin:24px auto">'+
  '<div style="display:flex;align-items:center;gap:13px;margin-bottom:24px">'+
   '<img id="spBrandHeaderLogo" src="'+settingEsc(platformSettings.logo||"/assets/netryx/images/netryx-icon-512.png")+'" style="width:48px;height:48px;object-fit:contain" alt="Netryx">'+
   '<div><h1 style="margin:0">App Settings</h1>'+
   '<div class="crumb">Netryx application branding</div></div>'+
  '</div>'+
  '<div class="card" style="padding:20px">'+
   '<label>Application name<input class="in" id="spName" value="'+settingEsc(platformSettings.name)+'" maxlength="140"></label>'+
   '<label style="display:block;margin-top:18px">Application logo'+
    '<input class="in" type="file" id="spLogo" accept="image/png,image/jpeg">'+
   '</label>'+
   '<div id="spLogoPreview" style="padding:12px 0">'+
    (platformSettings.logo?'<img src="'+settingEsc(platformSettings.logo)+'" style="max-width:170px;max-height:70px;object-fit:contain">':'<span class="crumb">Default Netryx logo</span>')+
   '</div>'+
   '<button type="button" class="btn" id="clear_spLogo">Use default logo</button>'+
   '<label style="display:block;margin-top:22px">Browser favicon'+
    '<input class="in" type="file" id="spFavicon" accept="image/png,image/jpeg,image/x-icon,.ico">'+
   '</label>'+
   '<div id="spFaviconPreview" style="padding:12px 0">'+
    (platformSettings.favicon?'<img src="'+settingEsc(platformSettings.favicon)+'" style="width:32px;height:32px;object-fit:contain">':'<span class="crumb">Default Netryx favicon</span>')+
   '</div>'+
   '<button type="button" class="btn" id="clear_spFavicon">Use default favicon</button>'+
  '</div>'+
  '<div style="display:flex;justify-content:flex-end;margin-top:16px">'+
   '<button type="button" class="btn pri" id="superSettingsSave" '+(!superSettingsLoaded?'disabled':'')+'>Save Changes</button>'+
  '</div>'+
 '</div>';
}

function superSettingsCard(key,icon,title,description){
 return '<button type="button" class="card" data-super-setting="'+key+'" '+
  'style="padding:20px;text-align:left;cursor:pointer;border:1px solid var(--border);color:var(--text);background:var(--card)">'+
  '<h3 style="margin:0 0 8px">'+title+'</h3>'+
  '<span class="crumb">'+description+'</span></button>';
}

function superSettingsSectionHTML(section){
 var d=platformSettings;
 var p="sp";
 var body="";

 if(section==="identity"){
  body='<div class="card" style="padding:18px">'+
   '<label>Platform name<input class="in" id="spName" value="'+settingEsc(d.name)+'"></label>'+
   '<label>Display name<input class="in" id="spDisplay" value="'+settingEsc(d.displayName)+'"></label>'+
   '<label>Platform logo<input class="in" type="file" id="spLogo" accept="image/png,image/jpeg"></label>'+
   '<div id="spLogoPreview" style="padding:12px">'+
    (d.logo?'<img src="'+settingEsc(d.logo)+'" style="max-width:170px;max-height:70px;object-fit:contain">':'No logo selected')+
   '</div><button type="button" class="btn" id="clear_spLogo">Remove logo</button>'+
  '</div>';
 }else if(section==="branding"){
  body='<div class="card" style="padding:18px">'+
   '<label>Primary colour<input class="in" type="color" id="spPrimary" value="'+settingEsc(d.primary)+'"></label>'+
   '<label>Secondary colour<input class="in" type="color" id="spSecondary" value="'+settingEsc(d.secondary)+'"></label>'+
   settingSelect("spTheme","Theme",[["Light","Light"],["Dark","Dark"]],d.theme)+
  '</div>';
 }else if(section==="regional"){
  body='<div class="card" style="padding:18px">'+
   settingSelect("spCurrency","Default currency",[["INR","INR - Indian Rupee"],["USD","USD - US Dollar"],["EUR","EUR - Euro"],["GBP","GBP - Pound Sterling"]],d.currency)+
   settingSelect("spTimezone","Timezone",[["Asia/Kolkata","India (Asia/Kolkata)"],["UTC","UTC"],["Europe/London","London"],["America/New_York","New York"]],d.timezone)+
   settingSelect("spDateFormat","Date format",[["DD/MM/YYYY","DD/MM/YYYY"],["MM/DD/YYYY","MM/DD/YYYY"],["YYYY-MM-DD","YYYY-MM-DD"]],d.dateFormat)+
  '</div>';
 }else if(section==="notifications"){
  body='<div class="card" style="padding:18px">'+
   '<label><input type="checkbox" id="spEmailAlerts" '+(d.emailAlerts?'checked':'')+'> Email notifications</label>'+
   '<label><input type="checkbox" id="spSystemAlerts" '+(d.systemAlerts?'checked':'')+'> System notifications</label>'+
  '</div>';
 }else if(section==="system"){
  body='<div class="card" style="padding:18px">'+
   settingSelect("spMaintenance","Maintenance mode",[["Disabled","Disabled"],["Enabled","Enabled"]],d.maintenanceMode)+
   settingSelect("spSessionTimeout","Session timeout",[["15","15 minutes"],["30","30 minutes"],["60","1 hour"],["120","2 hours"]],d.sessionTimeout)+
  '</div>';
 }else{
  return SET_SUPER();
 }

 return '<div style="max-width:850px;margin:20px auto">'+
  '<button type="button" class="btn" id="superSettingsBack">← Back to Settings</button>'+
  '<h1 style="margin:20px 0">'+
  ({identity:"Platform Identity",branding:"Branding",regional:"Regional Preferences",
    notifications:"Notifications",system:"System Preferences"}[section])+
  '</h1>'+body+
  '<div style="display:flex;justify-content:flex-end;margin-top:16px">'+
  '<button type="button" class="btn pri" id="superSettingsSave" '+(!superSettingsLoaded?'disabled':'')+'>Save Changes</button>'+
  '</div></div>';
}

function openSuperSettings(section){
 superSettingsSection=section;
 $("pg").innerHTML=superSettingsSectionHTML(section);
 bindSuperSettingsControls(section);
}

function bindSuperSettingsControls(section){
 var back=$("superSettingsBack");
 if(back)back.onclick=function(){
  superSettingsSection="";
  $("pg").innerHTML=SET_SUPER();
  bindSuperSettingsLanding();
 };

 var save=$("superSettingsSave");
 if(!save)return;

 if(section==="identity"){
  var input=$("spLogo");
  input.onchange=function(){
   var file=this.files&&this.files[0];
   if(!file)return;
   if(["image/png","image/jpeg"].indexOf(file.type)===-1||file.size>4*1024*1024){
    toast("Use PNG or JPEG images smaller than 4 MB.");
    this.value="";
    return;
   }
   var reader=new FileReader();
   reader.onload=function(e){
    platformSettings.logo=e.target.result;
    $("spLogoPreview").innerHTML='<img src="'+e.target.result+'" style="max-width:170px;max-height:70px;object-fit:contain">';
   };
   reader.readAsDataURL(file);
  };
  $("clear_spLogo").onclick=function(){
   platformSettings.logo="";
   input.value="";
   $("spLogoPreview").textContent="No logo selected";
  };
 }

 save.onclick=function(){
  if(!superSettingsLoaded){
   toast("Settings have not loaded yet.");
   return;
  }

  var values={
   identity:["name","spName"],displayName:["displayName","spDisplay"],
   branding:["primary","spPrimary"]
  };

  function read(id,key){
   var el=$(id);
   if(el)platformSettings[key]=el.type==="checkbox"?el.checked:el.value;
  }

  if(section==="identity"){
   read("spName","name");
   read("spDisplay","displayName");
  }else if(section==="branding"){
   read("spPrimary","primary");
   read("spSecondary","secondary");
   read("spTheme","theme");
  }else if(section==="regional"){
   read("spCurrency","currency");
   read("spTimezone","timezone");
   read("spDateFormat","dateFormat");
  }else if(section==="notifications"){
   read("spEmailAlerts","emailAlerts");
   read("spSystemAlerts","systemAlerts");
  }else if(section==="system"){
   read("spMaintenance","maintenanceMode");
   read("spSessionTimeout","sessionTimeout");
  }

  if(!platformSettings.name){
   toast("Enter the platform name.");
   return;
  }

  var map={
   platform_name:"name",display_name:"displayName",
   legal_name:"legalName",email:"email",phone:"phone",
   website:"website",address:"address",description:"description",
   logo:"logo",favicon:"favicon",primary_color:"primary",
   secondary_color:"secondary",theme:"theme",
   login_branding:"loginBranding",white_label:"whiteLabel",
   currency:"currency",timezone:"timezone",date_format:"dateFormat",
   time_format:"timeFormat",email_alerts:"emailAlerts",
   system_alerts:"systemAlerts",security_alerts:"securityAlerts",
   maintenance_mode:"maintenanceMode",session_timeout:"sessionTimeout",
   password_expiry:"passwordExpiry"
  };

  var payload={};
  Object.keys(map).forEach(function(field){
   payload[field]=platformSettings[map[field]];
  });

  save.disabled=true;
  tenantRequest("save_platform_settings",{settings:payload},true)
   .then(function(result){
    if(!result||!result.success||!result.data)
     throw new Error("Invalid settings save response.");

    var fields={
     name:"platform_name",displayName:"display_name",
     primary:"primary_color",secondary:"secondary_color",
     theme:"theme",currency:"currency",timezone:"timezone",
     dateFormat:"date_format",emailAlerts:"email_alerts",
     systemAlerts:"system_alerts",maintenanceMode:"maintenance_mode",
     sessionTimeout:"session_timeout",logo:"logo"
    };
    Object.keys(fields).forEach(function(key){
     if(result.data[fields[key]]!==undefined)
      platformSettings[key]=result.data[fields[key]];
    });
    toast("Platform settings saved successfully.");
    openSuperSettings(section);
   })
   .catch(function(error){
    console.error(error);
    toast("Could not save platform settings.");
   })
   .finally(function(){
    var button=$("superSettingsSave");
    if(button)button.disabled=false;
   });
 };
}

function bindSuperSettingsLanding(){
 [].forEach.call($("pg").querySelectorAll("[data-super-setting]"),function(card){
  card.onclick=function(){
   openSuperSettings(card.getAttribute("data-super-setting"));
  };
 });
}

function bindSuperSettingsPage(){
 if(superSettingsLoaded){
  bindCompactBrandingControls();
  return;
 }
 if(superSettingsLoading)return;

 superSettingsLoading=true;
 tenantRequest("get_platform_settings",{},false)
  .then(function(result){
   if(!result||!result.success||!result.data)
    throw new Error("Invalid platform settings response.");

   var data=result.data;
   if(data.platform_name!==undefined&&data.platform_name!==null)
    platformSettings.name=data.platform_name;
   if(data.logo!==undefined&&data.logo!==null)
    platformSettings.logo=data.logo;
   if(data.favicon!==undefined&&data.favicon!==null)
    platformSettings.favicon=data.favicon;

   superSettingsLoaded=true;
   $("pg").innerHTML=SET_SUPER();
   bindCompactBrandingControls();
   applyPlatformBranding();
  })
  .catch(function(error){
   console.error(error);
   toast("Could not load platform branding settings.");
  })
  .finally(function(){
   superSettingsLoading=false;
  });
}

function applyPlatformBranding(){
 var appName=platformSettings.name||"Netryx";
 var logo=platformSettings.logo||"/assets/netryx/images/netryx-icon-512.png";
 var favicon=platformSettings.favicon||"/assets/netryx/images/netryx-icon-512.png";

 document.title=appName;

 document.querySelectorAll(".brand-name").forEach(function(el){
  el.textContent=appName;
 });
 document.querySelectorAll(".brand img,.pf-brand img,#spBrandHeaderLogo").forEach(function(el){
  el.src=logo;
 });
 document.querySelectorAll(".pf-brand b").forEach(function(el){
  el.textContent=appName;
 });

 var icon=document.querySelector('link[rel~="icon"]');
 if(!icon){
  icon=document.createElement("link");
  icon.rel="icon";
  document.head.appendChild(icon);
 }
 icon.href=favicon;
}

function bindCompactBrandingControls(){
 var logoInput=$("spLogo");
 var faviconInput=$("spFavicon");
 var save=$("superSettingsSave");
 if(!logoInput||!faviconInput||!save)return;

 function bindImage(input,key,preview,isFavicon){
  input.onchange=function(){
   var file=this.files&&this.files[0];
   if(!file)return;

   var valid=["image/png","image/jpeg"];
   if(isFavicon){
    valid.push("image/x-icon","image/vnd.microsoft.icon");
   }
   if(valid.indexOf(file.type)===-1){
    toast(isFavicon?
     "Use PNG, JPEG or ICO for the favicon.":
     "Use PNG or JPEG for the logo.");
    this.value="";
    return;
   }
   if(file.size>4*1024*1024){
    toast("Brand images must be smaller than 4 MB.");
    this.value="";
    return;
   }

   var reader=new FileReader();
   reader.onload=function(event){
    platformSettings[key]=event.target.result;
    $(preview).innerHTML='<img src="'+event.target.result+'" style="'+
     (isFavicon?
      'width:32px;height:32px;':
      'max-width:170px;max-height:70px;')+
     'object-fit:contain">';
   };
   reader.readAsDataURL(file);
  };
 }

 bindImage(logoInput,"logo","spLogoPreview",false);
 bindImage(faviconInput,"favicon","spFaviconPreview",true);

 $("clear_spLogo").onclick=function(){
  platformSettings.logo="";
  logoInput.value="";
  $("spLogoPreview").textContent="Default Netryx logo";
 };

 $("clear_spFavicon").onclick=function(){
  platformSettings.favicon="";
  faviconInput.value="";
  $("spFaviconPreview").textContent="Default Netryx favicon";
 };

 save.onclick=function(){
  if(!superSettingsLoaded){
   toast("Platform settings have not loaded yet.");
   return;
  }

  var name=$("spName").value.trim();
  if(!name){
   toast("Enter the application name.");
   return;
  }

  platformSettings.name=name;
  save.disabled=true;

  tenantRequest("save_platform_settings",{
   settings:{
    platform_name:platformSettings.name,
    logo:platformSettings.logo,
    favicon:platformSettings.favicon
   }
  },true)
   .then(function(result){
    if(!result||!result.success||!result.data)
     throw new Error("Invalid platform branding save response.");

    var data=result.data;
    platformSettings.name=data.platform_name||name;
    platformSettings.logo=data.logo||"";
    platformSettings.favicon=data.favicon||"";

    applyPlatformBranding();
    toast("Application branding saved successfully.");

    $("pg").innerHTML=SET_SUPER();
    bindCompactBrandingControls();
   })
   .catch(function(error){
    console.error(error);
    toast("Could not save application branding.");
   })
   .finally(function(){
    var button=$("superSettingsSave");
    if(button)button.disabled=false;
   });
 };
}

function SET(isSuper){
 var d=isSuper?platformSettings:tenantSettings;
 var p=isSuper?"sp":"ad";
 var identity=isSuper?"Platform identity":"Business information";

 return '<div class="crumb">'+(isSuper?"Super admin":"Admin panel")+' / Settings</div>'+
 '<h1>Settings</h1>'+
 '<p class="crumb">Manage '+(isSuper?"Netryx platform":"your company")+
 ' information, branding, preferences and security.</p>'+
 '<div class="g2" style="margin:16px 0">'+
 '<div class="card" style="padding:18px"><h3>General information</h3>'+
 f(p+'Name',isSuper?"Platform name":"Business name",'value="'+settingEsc(d.name)+'"')+
 f(p+'Display','Display name','value="'+settingEsc(d.displayName)+'"')+
 f(p+'Legal','Legal business name','value="'+settingEsc(d.legalName)+'"')+
 f(p+'Email','Business email','value="'+settingEsc(d.email)+'"')+
 f(p+'Phone','Contact phone','value="'+settingEsc(d.phone)+'"')+
 f(p+'Website','Website','value="'+settingEsc(d.website)+'"')+
 '<label>Business address<textarea class="in" id="'+p+'Address" rows="3">'+
 settingEsc(d.address)+'</textarea></label>'+
 '<label>Description<textarea class="in" id="'+p+'Description" rows="3">'+
 settingEsc(d.description)+'</textarea></label></div>'+

 '<div class="card" style="padding:18px"><h3>Branding & appearance</h3>'+
 '<label>Logo<input class="in" type="file" id="'+p+
 'Logo" accept="image/png,image/jpeg,image/svg+xml"></label>'+
 '<div id="'+p+'LogoPreview" style="margin:8px 0;padding:12px;min-height:70px;background:var(--bg);border-radius:8px;display:flex;align-items:center;justify-content:center">'+
 (d.logo?'<img src="'+d.logo+'" style="max-width:170px;max-height:70px;object-fit:contain">':'<span class="crumb">No logo selected</span>')+
 '</div><button type="button" class="btn" id="clear_'+p+'Logo">Remove logo</button>'+
 '<label style="margin-top:12px">Favicon<input class="in" type="file" id="'+p+
 'Favicon" accept=".ico,image/png,image/jpeg,image/svg+xml"></label>'+
 '<div id="'+p+'FaviconPreview" style="margin:8px 0;padding:12px;min-height:60px;background:var(--bg);border-radius:8px;display:flex;align-items:center;justify-content:center">'+
 (d.favicon?'<img src="'+d.favicon+'" style="width:32px;height:32px;object-fit:contain">':'<span class="crumb">No favicon selected</span>')+
 '</div><button type="button" class="btn" id="clear_'+p+'Favicon">Remove favicon</button>'+
 '<div class="g2" style="margin-top:14px">'+
 '<label>Primary colour<input class="in" type="color" id="'+p+'Primary" value="'+settingEsc(d.primary)+'"></label>'+
 '<label>Secondary colour<input class="in" type="color" id="'+p+'Secondary" value="'+settingEsc(d.secondary)+'"></label>'+
 settingSelect(p+'Theme','Theme',[["Light","Light"],["Dark","Dark"]],d.theme)+
 settingSelect(p+'Login','Login page branding',[["Enabled","Enabled"],["Disabled","Disabled"]],d.loginBranding)+
 (isSuper?settingSelect(p+'WhiteLabel','Tenant white-label availability',[["Enabled","Enabled"],["Disabled","Disabled"]],d.whiteLabel):'')+
 '</div></div></div>'+

 '<div class="g2" style="margin:14px 0">'+
 '<div class="card" style="padding:18px"><h3>Regional preferences</h3>'+
 settingSelect(p+'Currency','Default currency',[["INR","INR - Indian Rupee"],["USD","USD - US Dollar"],["EUR","EUR - Euro"],["GBP","GBP - Pound Sterling"]],d.currency)+
 settingSelect(p+'Timezone','Timezone',[["Asia/Kolkata","India (Asia/Kolkata)"],["UTC","UTC"],["Europe/London","London"],["America/New_York","New York"]],d.timezone)+
 settingSelect(p+'DateFormat','Date format',[["DD/MM/YYYY","DD/MM/YYYY"],["MM/DD/YYYY","MM/DD/YYYY"],["YYYY-MM-DD","YYYY-MM-DD"]],d.dateFormat)+
 settingSelect(p+'TimeFormat','Time format',[["12-hour","12-hour"],["24-hour","24-hour"]],d.timeFormat)+
 '</div>'+
 '<div class="card" style="padding:18px"><h3>Notifications</h3>'+
 '<p class="crumb">Choose which alerts you want to receive.</p>'+
 '<label><input type="checkbox" id="'+p+'EmailAlerts" '+(d.emailAlerts?'checked':'')+'> Email notifications</label>'+
 '<label><input type="checkbox" id="'+p+'SystemAlerts" '+(d.systemAlerts?'checked':'')+'> System notifications</label>'+
 '<label><input type="checkbox" id="'+p+'SecurityAlerts" '+(d.securityAlerts?'checked':'')+'> Security alerts</label>'+
 '</div></div>'+

 '<div class="g2" style="margin:14px 0">'+
 '<div class="card" style="padding:18px"><h3>Account & security</h3>'+
 '<p class="crumb">Change your login password securely.</p>'+
 '<label>Current password<input class="in" type="password" disabled placeholder="Backend integration required"></label>'+
 '<label>New password<input class="in" type="password" disabled placeholder="Backend integration required"></label>'+
 '<label>Confirm new password<input class="in" type="password" disabled placeholder="Backend integration required"></label>'+
 '<button class="btn" type="button" disabled>Change password · Coming soon</button>'+
 '<p class="crumb" style="margin-top:12px">Active sessions and login history will be available after security backend integration.</p>'+
 '</div>'+
 '<div class="card" style="padding:18px"><h3>System preferences</h3>'+
 (isSuper?
  settingSelect(p+'Maintenance','Maintenance mode',[["Disabled","Disabled"],["Enabled","Enabled"]],d.maintenanceMode):
  '<p class="crumb">Platform maintenance settings are managed by Netryx Super Admin.</p>')+
 settingSelect(p+'SessionTimeout','Session timeout',[["15","15 minutes"],["30","30 minutes"],["60","1 hour"],["120","2 hours"]],d.sessionTimeout)+
 settingSelect(p+'PasswordExpiry','Password expiry policy',[["30","30 days"],["60","60 days"],["90","90 days"],["Never","Never"]],d.passwordExpiry)+
 '<p class="crumb" style="margin-top:12px">Backup configuration is managed separately under Backups.</p>'+
 '</div></div>'+
 '<div style="display:flex;justify-content:flex-end;margin:16px 0">'+
 '<button class="btn pri" id="save_'+p+'">Save Settings</button></div>'+
 '<p class="crumb">Settings currently remain in this browser session. Permanent saving and account-security actions require backend integration.</p>';
}

function bindSettingsPage(isSuper){
 var p=isSuper?"sp":"ad";
 var target=isSuper?platformSettings:tenantSettings;
 settingsDraft=Object.assign({},target);

 function applyPlatformSettings(data){
  if(!data)return;
  var map={
   name:"platform_name",displayName:"display_name",
   legalName:"legal_name",email:"email",phone:"phone",
   website:"website",address:"address",description:"description",
   primary:"primary_color",secondary:"secondary_color",
   theme:"theme",loginBranding:"login_branding",
   whiteLabel:"white_label",currency:"currency",
   timezone:"timezone",dateFormat:"date_format",
   timeFormat:"time_format",emailAlerts:"email_alerts",
   systemAlerts:"system_alerts",securityAlerts:"security_alerts",
   maintenanceMode:"maintenance_mode",sessionTimeout:"session_timeout",
   passwordExpiry:"password_expiry",logo:"logo",favicon:"favicon"
  };
  Object.keys(map).forEach(function(key){
   if(data[map[key]]!==undefined&&data[map[key]]!==null)
    target[key]=data[map[key]];
  });
  ["emailAlerts","systemAlerts","securityAlerts"].forEach(function(k){
   target[k]=!!Number(target[k]);
  });
  settingsDraft=Object.assign({},target);
  var fields={
   name:"Name",displayName:"Display",legalName:"Legal",email:"Email",
   phone:"Phone",website:"Website",address:"Address",
   description:"Description",primary:"Primary",secondary:"Secondary",
   theme:"Theme",loginBranding:"Login",whiteLabel:"WhiteLabel",
   currency:"Currency",timezone:"Timezone",dateFormat:"DateFormat",
   timeFormat:"TimeFormat",sessionTimeout:"SessionTimeout",
   passwordExpiry:"PasswordExpiry",maintenanceMode:"Maintenance"
  };
  Object.keys(fields).forEach(function(key){
   var el=$(p+fields[key]);
   if(el)el.value=target[key]||"";
  });
  ["emailAlerts","systemAlerts","securityAlerts"].forEach(function(key){
   var el=$(p+key.charAt(0).toUpperCase()+key.slice(1));
   if(el)el.checked=!!target[key];
  });
  ["Logo","Favicon"].forEach(function(kind){
   var key=kind.toLowerCase();
   $(p+kind+"Preview").innerHTML=target[key]?
    '<img src="'+settingEsc(target[key])+'" style="max-width:'+
    (kind==="Logo"?"170px":"32px")+
    ';max-height:70px;object-fit:contain">':
    '<span class="crumb">No '+key+' selected</span>';
  });
 }

 if(isSuper){
  $("save_"+p).disabled=true;
  tenantRequest("get_platform_settings",{},false).then(function(result){
   if(!result||!result.success||!result.data)
    throw new Error("Invalid settings response.");
   applyPlatformSettings(result.data);
   $("save_"+p).disabled=false;
  }).catch(function(error){
   console.error(error);
   toast("Could not load platform settings. Save is disabled.");
  });
 }

 ["Logo","Favicon"].forEach(function(kind){
  var input=$(p+kind);
  var key=kind.toLowerCase();

  input.onchange=function(){
   var file=this.files&&this.files[0];
   if(!file)return;
   var validTypes=["image/png","image/jpeg"];
   if(kind==="Favicon"&&
      (file.name.toLowerCase().endsWith(".ico")||
       file.type==="image/x-icon"||
       file.type==="image/vnd.microsoft.icon")){
    validTypes.push(file.type);
   }
   if(validTypes.indexOf(file.type)===-1){
    toast("Use PNG or JPEG images; ICO is supported for favicons");
    this.value="";
    return;
   }
   if(file.size>4*1024*1024){
    toast("Image must be smaller than 4 MB");
    this.value="";
    return;
   }
   var reader=new FileReader();
   reader.onload=function(ev){
    settingsDraft[key]=ev.target.result;
    $(p+kind+"Preview").innerHTML=
     '<img src="'+ev.target.result+'" style="max-width:'+
     (kind==="Logo"?"170px":"32px")+
     ';max-height:70px;object-fit:contain">';
   };
   reader.readAsDataURL(file);
  };

  $("clear_"+p+kind).onclick=function(){
   settingsDraft[key]="";
   input.value="";
   $(p+kind+"Preview").innerHTML=
    '<span class="crumb">No '+key+' selected</span>';
  };
 });

 $("save_"+p).onclick=function(){
  var fields={
   name:"Name",displayName:"Display",legalName:"Legal",email:"Email",
   phone:"Phone",website:"Website",address:"Address",
   description:"Description",primary:"Primary",secondary:"Secondary",
   theme:"Theme",loginBranding:"Login",currency:"Currency",
   timezone:"Timezone",dateFormat:"DateFormat",timeFormat:"TimeFormat",
   sessionTimeout:"SessionTimeout",passwordExpiry:"PasswordExpiry"
  };

  Object.keys(fields).forEach(function(key){
   var el=$(p+fields[key]);
   if(el)settingsDraft[key]=el.value.trim();
  });

  ["emailAlerts","systemAlerts","securityAlerts"].forEach(function(key){
   var el=$(p+key.charAt(0).toUpperCase()+key.slice(1));
   if(el)settingsDraft[key]=el.checked;
  });

  if(!settingsDraft.name){
   toast(isSuper?"Enter the platform name":"Enter the business name");
   return;
  }

  if(isSuper){
   settingsDraft.whiteLabel=$(p+"WhiteLabel").value;
   settingsDraft.maintenanceMode=$(p+"Maintenance").value;
   var map={
    platform_name:"name",display_name:"displayName",
    legal_name:"legalName",email:"email",phone:"phone",
    website:"website",address:"address",description:"description",
    logo:"logo",favicon:"favicon",primary_color:"primary",
    secondary_color:"secondary",theme:"theme",
    login_branding:"loginBranding",white_label:"whiteLabel",
    currency:"currency",timezone:"timezone",date_format:"dateFormat",
    time_format:"timeFormat",email_alerts:"emailAlerts",
    system_alerts:"systemAlerts",security_alerts:"securityAlerts",
    maintenance_mode:"maintenanceMode",session_timeout:"sessionTimeout",
    password_expiry:"passwordExpiry"
   };
   var payload={};
   Object.keys(map).forEach(function(field){
    payload[field]=settingsDraft[map[field]];
   });
   var saveButton=$("save_"+p);
   saveButton.disabled=true;
   tenantRequest("save_platform_settings",{settings:payload},true)
    .then(function(result){
     if(!result||!result.success||!result.data)
      throw new Error("Invalid settings save response.");
     applyPlatformSettings(result.data);
     toast("Platform settings saved successfully");
    })
    .catch(function(error){
     console.error(error);
     toast("Could not save platform settings");
    })
    .finally(function(){saveButton.disabled=false;});
   return;
  }

  Object.assign(target,settingsDraft);
  toast("Settings saved in this browser session");
 };
}
function billEsc(value){
 return String(value==null?"":value).replace(/[&<>"']/g,function(c){
  return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
 });
}

function billAmount(value,currency){
 var n=Number(value);
 if(value===null||value===undefined||value==="")return "—";
 if(!isFinite(n))return "—";
 return (currency?billEsc(currency)+" ":"")+n.toLocaleString("en-IN",{minimumFractionDigits:2,maximumFractionDigits:2});
}

function billTable(headers,rows,emptyText){
 if(!rows.length)return '<div class="billing-empty">'+billEsc(emptyText)+'</div>';
 return '<div class="billing-table-wrap"><table class="billing-table"><thead><tr>'+
  headers.map(function(h){return '<th>'+billEsc(h)+'</th>'}).join('')+
  '</tr></thead><tbody>'+
  rows.map(function(row){return '<tr>'+row.map(function(cell){return '<td>'+billEsc(cell==null||cell===""?"—":cell)+'</td>'}).join('')+'</tr>'}).join('')+
  '</tbody></table></div>';
}


function BACKUPS(){
 return '<div class="backup-page">'+
  '<div class="crumb">Super admin / Platform</div>'+
  '<div class="backup-heading">'+
   '<div><h1>Backups</h1>'+
   '<p class="backup-intro">Protect platform data and manage backup and restore operations.</p></div>'+
   '<button class="btn pri backup-disabled" type="button" disabled title="Available after backup backend integration">Create Backup · Coming soon</button>'+
  '</div>'+

  '<div class="backup-kpis">'+
   '<div class="backup-kpi"><small>Backup service</small><b>Not connected</b><span>Backend integration pending</span></div>'+
   '<div class="backup-kpi"><small>Last backup</small><b>—</b><span>No backup history available</span></div>'+
   '<div class="backup-kpi"><small>Backup storage</small><b>—</b><span>Storage usage unavailable</span></div>'+
   '<div class="backup-kpi"><small>Automatic schedule</small><b>Not configured</b><span>Scheduling is not active</span></div>'+
  '</div>'+

  '<div class="backup-notice"><strong>Backup service is not connected.</strong> This screen is currently the UI only. No backup has been created, and no schedule or restore operation is active.</div>'+

  '<section class="backup-panel">'+
   '<h2>Backup History</h2>'+
   '<p>Review completed backups and their status.</p>'+
   '<div class="backup-table-wrap"><table class="backup-table">'+
    '<thead><tr><th>Backup ID</th><th>Backup type</th><th>Created</th><th>Size</th><th>Status</th><th>Actions</th></tr></thead>'+
    '<tbody><tr><td colspan="6"><div class="backup-empty">No backup records available yet. Your backup history will appear here once the service is connected.</div></td></tr></tbody>'+
   '</table></div>'+
  '</section>'+

  '<section class="backup-panel">'+
   '<h2>Backup Settings</h2>'+
   '<p>Configure automatic backups and retention policies. Settings will become available after backend integration.</p>'+
   '<div class="backup-settings-grid">'+
    '<div class="backup-setting"><label for="backup-frequency">Backup frequency</label>'+
     '<select class="in" id="backup-frequency" disabled><option>Daily</option><option>Weekly</option><option>Monthly</option></select>'+
     '<small>Choose how often automatic backups should run.</small></div>'+
    '<div class="backup-setting"><label for="backup-retention">Retention period</label>'+
     '<select class="in" id="backup-retention" disabled><option>7 days</option><option>15 days</option><option>30 days</option><option>90 days</option></select>'+
     '<small>Choose how long backup copies should be retained.</small></div>'+
   '</div>'+
   '<div class="backup-setting" style="margin-top:16px">'+
    '<label>Include in backup</label>'+
    '<div class="backup-includes">'+
     '<label><input type="checkbox" checked disabled> Database</label>'+
     '<label><input type="checkbox" checked disabled> Public and private files</label>'+
     '<label><input type="checkbox" checked disabled> Site configuration</label>'+
    '</div>'+
   '</div>'+
   '<button class="btn backup-disabled" type="button" disabled style="margin-top:16px" title="Available after backup backend integration">Save Backup Settings · Coming soon</button>'+
  '</section>'+

  '<section class="backup-panel">'+
   '<h2>Restore & Recovery</h2>'+
   '<p>Restore a site from a verified backup when recovery is required.</p>'+
   '<div class="backup-notice">Restore will require a valid backup, integrity verification, and confirmation before any existing site data is replaced.</div>'+
   '<button class="btn backup-disabled" type="button" disabled title="Available after backup and restore integration">Restore Backup · Coming soon</button>'+
  '</section>'+
 '</div>';
}

function SUPPORT_REQUESTS(){
 return '<div class="support-page">'+
  '<div class="crumb">Super admin / Platform</div>'+
  '<div class="support-heading">'+
   '<div><h1>Support Requests</h1>'+
   '<p class="support-intro">Review and manage support requests submitted by tenants.</p></div>'+
   '<button class="btn support-disabled" type="button" disabled title="Available after support backend integration">Manage Support · Coming soon</button>'+
  '</div>'+
  '<div class="support-kpis">'+
   '<div class="support-kpi"><small>Total Requests</small><b>—</b><span>All submitted requests</span></div>'+
   '<div class="support-kpi"><small>Open</small><b>—</b><span>Awaiting support</span></div>'+
   '<div class="support-kpi"><small>In Progress</small><b>—</b><span>Currently being handled</span></div>'+
   '<div class="support-kpi"><small>Resolved</small><b>—</b><span>Successfully completed</span></div>'+
  '</div>'+
  '<div class="support-notice"><strong>Support request backend is not connected.</strong> This page is currently the UI only. No ticket records, replies, or status updates are available yet.</div>'+
  '<section class="support-panel">'+
   '<h2>All Support Requests</h2>'+
   '<p>Search requests and review their priority, status and tenant details.</p>'+
   '<div class="support-toolbar">'+
    '<div class="support-filters">'+
     '<input class="in" type="search" placeholder="Search by ID, tenant or subject..." disabled>'+
     '<select class="in" disabled>'+
      '<option>All statuses</option><option>Open</option><option>In Progress</option><option>Resolved</option><option>Closed</option>'+
     '</select>'+
     '<select class="in" disabled>'+
      '<option>All priorities</option><option>Low</option><option>Medium</option><option>High</option><option>Urgent</option>'+
     '</select>'+
    '</div>'+
   '</div>'+
   '<div class="support-table-wrap">'+
    '<table class="support-table">'+
     '<thead><tr><th>Request ID</th><th>Tenant</th><th>Subject</th><th>Category</th><th>Priority</th><th>Submitted</th><th>Status</th><th>Action</th></tr></thead>'+
     '<tbody><tr><td colspan="8"><div class="support-empty">No support requests available yet. Requests submitted by tenants will appear here once the support service is connected.</div></td></tr></tbody>'+
    '</table>'+
   '</div>'+
  '</section>'+
  '<section class="support-panel">'+
   '<h2>Request Details</h2>'+
   '<p>Select a request from the list to view its conversation, attachments and activity history. This section will be available after backend integration.</p>'+
   '<div class="support-empty">No request selected.</div>'+
  '</section>'+
 '</div>';
}

function PLATFORM_TEAM(){
 return '<div class="platform-team-page">'+
  '<div class="crumb">Super admin / Platform</div>'+
  '<div class="platform-team-heading">'+
   '<div><h1>Platform Team</h1>'+
   '<p class="platform-team-intro">Manage the people responsible for operating and supporting the Netryx platform.</p></div>'+
   '<button class="btn platform-team-disabled" type="button" disabled title="Available after team management backend integration">Invite Team Member · Coming soon</button>'+
  '</div>'+
  '<div class="platform-team-kpis">'+
   '<div class="platform-team-kpi"><small>Total Members</small><b>—</b><span>All platform team members</span></div>'+
   '<div class="platform-team-kpi"><small>Active</small><b>—</b><span>Currently active members</span></div>'+
   '<div class="platform-team-kpi"><small>Inactive</small><b>—</b><span>Inactive team accounts</span></div>'+
   '<div class="platform-team-kpi"><small>Pending Invitations</small><b>—</b><span>Invitations awaiting response</span></div>'+
  '</div>'+
  '<div class="platform-team-notice"><strong>Team management backend is not connected.</strong> No member records, invitations or role changes are being loaded or saved on this page.</div>'+
  '<section class="platform-team-panel">'+
   '<h2>Team Members</h2>'+
   '<p>View platform team accounts, responsibilities and access roles.</p>'+
   '<div class="platform-team-toolbar">'+
    '<input class="in" type="search" placeholder="Search name or email..." disabled>'+
    '<select class="in" disabled><option>All roles</option><option>Platform Owner</option><option>Platform Admin</option><option>Support</option><option>Technical</option></select>'+
    '<select class="in" disabled><option>All statuses</option><option>Active</option><option>Inactive</option><option>Pending</option></select>'+
   '</div>'+
   '<div class="platform-team-table-wrap">'+
    '<table class="platform-team-table">'+
     '<thead><tr><th>Member</th><th>Email</th><th>Role</th><th>Joined</th><th>Status</th><th>Actions</th></tr></thead>'+
     '<tbody><tr><td colspan="6"><div class="platform-team-empty">No platform team members available yet. Team records will appear here after backend integration.</div></td></tr></tbody>'+
    '</table>'+
   '</div>'+
  '</section>'+
  '<section class="platform-team-panel">'+
   '<h2>Roles & Permissions</h2>'+
   '<p>Define access to platform administration, tenant operations, billing and technical monitoring.</p>'+
   '<div class="platform-team-empty">Role and permission management will be available after backend integration.</div>'+
  '</section>'+
 '</div>';
}

function SYSTEM_HEALTH(){
 var services=["Frappe Web Server","Database","Redis Cache","Redis Queue","Socket.IO","Background Workers","Scheduler","File Storage"];
 return '<div class="system-health-page">'+
  '<div class="crumb">Super admin / Platform</div>'+
  '<div class="system-health-heading">'+
   '<div><h1>System Health</h1>'+
   '<p class="system-health-intro">Monitor the availability and performance of Netryx platform services.</p></div>'+
   '<button class="btn" type="button" disabled title="Available after monitoring backend integration">Refresh Status · Coming soon</button>'+
  '</div>'+
  '<div class="system-health-kpis">'+
   '<div class="system-health-kpi"><small>Overall Status</small><b>Unavailable</b><span>Live monitoring not connected</span></div>'+
   '<div class="system-health-kpi"><small>Services Monitored</small><b>—</b><span>Live service checks unavailable</span></div>'+
   '<div class="system-health-kpi"><small>Active Incidents</small><b>—</b><span>Incident feed not connected</span></div>'+
   '<div class="system-health-kpi"><small>Last Health Check</small><b>—</b><span>No monitoring timestamp</span></div>'+
  '</div>'+
  '<div class="system-health-notice"><strong>Live monitoring is not connected.</strong> Service states and performance metrics are unavailable. This page does not perform real health checks, and no service is being reported as healthy or unhealthy.</div>'+
  '<section class="system-health-panel">'+
   '<h2>Infrastructure Services</h2>'+
   '<p>Service availability will be displayed here when monitoring checks are integrated.</p>'+
   '<div class="system-health-grid">'+
    services.map(function(name){
     return '<div class="system-health-service"><div><strong>'+name+'</strong><small>Health check not configured</small></div><span class="system-health-unavailable">Unavailable</span></div>';
    }).join('')+
   '</div>'+
  '</section>'+
  '<section class="system-health-panel">'+
   '<h2>Resource Monitoring</h2>'+
   '<p>Live resource utilization for the platform host and application services.</p>'+
   '<div class="system-health-grid">'+
    '<div class="system-health-service"><div><strong>CPU Usage</strong><small>Processor utilization</small></div><span class="system-health-unavailable">—</span></div>'+
    '<div class="system-health-service"><div><strong>Memory Usage</strong><small>RAM utilization</small></div><span class="system-health-unavailable">—</span></div>'+
    '<div class="system-health-service"><div><strong>Disk Usage</strong><small>Storage utilization</small></div><span class="system-health-unavailable">—</span></div>'+
    '<div class="system-health-service"><div><strong>Network</strong><small>Connectivity and traffic</small></div><span class="system-health-unavailable">—</span></div>'+
   '</div>'+
  '</section>'+
  '<section class="system-health-panel">'+
   '<h2>Recent System Events</h2>'+
   '<p>Service warnings, incidents and recovery events will appear here.</p>'+
   '<div class="system-health-empty">No system event records available. Event history will appear after monitoring integration.</div>'+
  '</section>'+
 '</div>';
}

function ANNOUNCEMENTS(){
 return '<div class="announcement-page">'+
  '<div class="crumb">Super admin / Platform</div>'+
  '<div class="announcement-heading">'+
   '<div><h1>Announcements</h1>'+
   '<p class="announcement-intro">Share platform updates, service notices and important information with tenants.</p></div>'+
   '<button class="btn announcement-disabled" type="button" disabled title="Available after announcements backend integration">Publish Announcement · Coming soon</button>'+
  '</div>'+
  '<div class="announcement-kpis">'+
   '<div class="announcement-kpi"><small>Total Announcements</small><b>—</b><span>All platform announcements</span></div>'+
   '<div class="announcement-kpi"><small>Published</small><b>—</b><span>Visible to selected audience</span></div>'+
   '<div class="announcement-kpi"><small>Drafts</small><b>—</b><span>Saved unpublished items</span></div>'+
   '<div class="announcement-kpi"><small>Scheduled</small><b>—</b><span>Pending publication</span></div>'+
  '</div>'+
  '<div class="announcement-notice"><strong>Announcements backend is not connected.</strong> This page is currently the UI only. Saving, publishing and scheduling announcements are not active.</div>'+
  '<div class="announcement-layout">'+
   '<section class="announcement-panel">'+
    '<h2>Create Announcement</h2>'+
    '<p>Prepare a platform message and choose which tenants should receive it.</p>'+
    '<div class="announcement-form-grid">'+
     '<div class="announcement-field full"><label for="announcement-title">Announcement title</label>'+
      '<input class="in" id="announcement-title" type="text" placeholder="Enter announcement title" disabled></div>'+
     '<div class="announcement-field"><label for="announcement-category">Category</label>'+
      '<select class="in" id="announcement-category" disabled>'+
       '<option>General update</option><option>Maintenance</option><option>New feature</option><option>Security notice</option><option>Service disruption</option>'+
      '</select></div>'+
     '<div class="announcement-field"><label for="announcement-audience">Audience</label>'+
      '<select class="in" id="announcement-audience" disabled>'+
       '<option>All tenants</option><option>Active tenants</option><option>Selected tenants</option>'+
      '</select></div>'+
     '<div class="announcement-field full"><label for="announcement-message">Message</label>'+
      '<textarea class="in" id="announcement-message" placeholder="Write your announcement..." disabled></textarea>'+
      '<small>Keep messages clear and include any important dates or actions.</small></div>'+
     '<div class="announcement-field"><label for="announcement-publish">Publication</label>'+
      '<select class="in" id="announcement-publish" disabled>'+
       '<option>Publish immediately</option><option>Schedule for later</option><option>Save as draft</option>'+
      '</select></div>'+
     '<div class="announcement-field"><label for="announcement-date">Schedule date and time</label>'+
      '<input class="in" id="announcement-date" type="datetime-local" disabled>'+
     '</div>'+
    '</div>'+
    '<div class="announcement-actions">'+
     '<button class="btn announcement-disabled" type="button" disabled>Save Draft · Coming soon</button>'+
     '<button class="btn pri announcement-disabled" type="button" disabled>Publish · Coming soon</button>'+
    '</div>'+
   '</section>'+
   '<section class="announcement-panel">'+
    '<h2>Announcement Preview</h2>'+
    '<p>Preview how a platform announcement will be presented.</p>'+
    '<div class="announcement-preview">Your announcement preview will appear here when the editor is connected.</div>'+
    '<div class="announcement-notice">Check the title, message and target audience before publishing. Published announcements may be visible to tenant users.</div>'+
   '</section>'+
  '</div>'+
  '<section class="announcement-panel">'+
   '<h2>Announcement History</h2>'+
   '<p>Review published announcements, drafts and scheduled updates.</p>'+
   '<div class="announcement-toolbar">'+
    '<input class="in" type="search" placeholder="Search announcements..." disabled>'+
    '<select class="in" disabled><option>All statuses</option><option>Published</option><option>Draft</option><option>Scheduled</option></select>'+
    '<select class="in" disabled><option>All categories</option><option>General update</option><option>Maintenance</option><option>New feature</option><option>Security notice</option></select>'+
   '</div>'+
   '<div class="announcement-table-wrap">'+
    '<table class="announcement-table">'+
     '<thead><tr><th>Title</th><th>Category</th><th>Audience</th><th>Created</th><th>Publish date</th><th>Status</th><th>Actions</th></tr></thead>'+
     '<tbody><tr><td colspan="7"><div class="announcement-empty">No announcements available yet. Your announcements will appear here after the backend is connected.</div></td></tr></tbody>'+
    '</table>'+
   '</div>'+
  '</section>'+
 '</div>';
}

function BILL(){
 return '<div class="billing-page">'+
  '<div class="crumb">Super admin / Platform</div>'+
  '<div class="billing-heading">'+
   '<div><h1>Billing</h1>'+
   '<p class="billing-intro">Track tenant invoices, collections and subscriptions.</p></div>'+
   '<button class="btn" type="button" id="billing-generate" disabled title="Available when the billing backend is connected">Generate Invoices · Coming soon</button>'+
  '</div>'+
  '<div id="billing-kpis" class="billing-kpis">'+
   '<div class="billing-kpi"><small>Collected</small><b>—</b><span>Payments received</span></div>'+
   '<div class="billing-kpi"><small>Outstanding</small><b>—</b><span>Pending payments</span></div>'+
   '<div class="billing-kpi"><small>Overdue invoices</small><b>—</b><span>Past due date</span></div>'+
   '<div class="billing-kpi"><small>Total invoices</small><b>—</b><span>All invoice records</span></div>'+
  '</div>'+
  '<div id="billing-message" class="billing-message">Billing backend is not connected. Financial figures will appear here when it is ready.</div>'+
  '<section class="billing-section billing-panel">'+
   '<div class="billing-section-heading"><div><h2>Invoices</h2>'+
   '<p class="crumb">View and track tenant billing records.</p></div>'+
   '<div class="billing-filters">'+
    '<input class="in" id="billing-search" type="search" placeholder="Search invoice or tenant..." disabled>'+
    '<select class="in" id="billing-status" disabled>'+
     '<option value="">All statuses</option><option>Paid</option><option>Unpaid</option><option>Overdue</option><option>Cancelled</option>'+
    '</select>'+
   '</div></div>'+
   '<div id="billing-invoices"></div>'+
  '</section>'+
  '<section class="billing-section billing-panel">'+
   '<h2>Subscriptions</h2>'+
   '<p class="crumb">Tenant subscription status and billing periods. Plan features and prices are managed under Plans.</p>'+
   '<div id="billing-subscriptions"></div>'+
  '</section>'+
  '<section class="billing-section billing-panel">'+
   '<h2>Billing Settings</h2>'+
   '<p class="crumb">Platform-wide invoice and tax configuration.</p>'+
   '<div class="billing-settings-note">GST details, billing address and invoice numbering will be configured here.</div>'+
  '</section>'+
 '</div>';
}
function loadBilling(){
 var message=$("billing-message");
 if(!message)return;

 message.textContent="Netryx billing backend is not connected yet. Financial records will appear here once it is ready.";

 $("billing-invoices").innerHTML=
  '<div class="billing-empty">No invoice records available yet.</div>';

 $("billing-subscriptions").innerHTML=
  '<div class="billing-empty">No subscription records available yet.</div>';
}


var myProfileData = null;
var myProfileEditing = false;

function profileRequest(method,args,isPost){
 var url="/api/method/netryx.api."+method;
 var options={method:isPost?"POST":"GET",credentials:"same-origin",cache:"no-store"};
 if(isPost){
  options.headers={
   "Content-Type":"application/json",
   "X-Frappe-CSRF-Token":frappe.csrf_token
  };
  options.body=JSON.stringify(args||{});
 }else{
  url+="?"+new URLSearchParams(args||{}).toString();
 }
 return fetch(url,options).then(function(response){
  return response.json().then(function(data){
   if(!response.ok||data.exc||data.exception){
    var message="Profile request failed.";
    if(data._server_messages){
     try{
      var messages=JSON.parse(data._server_messages);
      if(messages.length)message=JSON.parse(messages[0]).message||message;
     }catch(ignore){}
    }
    throw new Error(message);
   }
   return data.message;
  });
 });
}

function profileHTML(d,editing){
 var name=d.name||d.first_name||d.email||"User";
 var avatar='<div style="position:relative;width:104px;height:104px;flex-shrink:0">'+
  (d.user_image?
   '<img src="'+settingEsc(d.user_image)+'" alt="Profile photo" style="width:104px;height:104px;border-radius:50%;object-fit:cover;border:3px solid var(--line)">' :
   '<div style="width:104px;height:104px;border-radius:50%;background:#171717;color:#fff;display:grid;place-items:center;font-size:38px;font-weight:700;border:3px solid var(--line)">'+
   settingEsc((name.trim()[0]||"U").toUpperCase())+'</div>')+
  '<label for="profilePhoto" title="Change profile photo" style="position:absolute;right:0;bottom:0;width:32px;height:32px;border-radius:50%;background:#f47721;color:white;border:2px solid white;display:grid;place-items:center;cursor:pointer;font-size:17px">✎</label>'+
  '<input type="file" id="profilePhoto" accept="image/png,image/jpeg,image/webp" style="display:none"></div>';

 var html='<div style="max-width:850px;margin:20px auto">'+
  '<button type="button" class="btn" id="profileBack">← Back</button>'+
  '<div style="display:flex;align-items:center;gap:18px;margin:22px 0">'+
   avatar+
   '<div><h1 style="margin:0">'+settingEsc(name)+'</h1>'+
   '<div class="crumb">'+settingEsc(d.email||"")+'</div>'+
   '<div class="crumb" style="margin-top:5px">'+(d.age==null?"Age not provided":settingEsc(d.age)+" years old")+'</div></div>'+
  '</div>';

 if(editing){
  html+='<div class="card"><h2>Edit Profile</h2><div class="g2" style="margin-top:16px">'+
   '<label>First name<input class="in" id="profileFirst" value="'+settingEsc(d.first_name)+'" required></label>'+
   '<label>Last name<input class="in" id="profileLast" value="'+settingEsc(d.last_name)+'"></label>'+
   '<label>Email address<input class="in" value="'+settingEsc(d.email)+'" disabled></label>'+
   '<label>Date of birth<input class="in" type="date" id="profileBirth" value="'+settingEsc(d.birth_date)+'"></label>'+
   '<label>Location<input class="in" id="profileLocation" value="'+settingEsc(d.location)+'"></label>'+
   '</div><label>About me<textarea class="in" id="profileBio" rows="3">'+settingEsc(d.bio)+'</textarea></label>'+
   '<div style="display:flex;gap:10px;justify-content:flex-end;margin-top:12px">'+
    '<button type="button" class="btn" id="profileCancel">Cancel</button>'+
    '<button type="button" class="btn pri" id="profileSave">Save Profile</button>'+
   '</div></div>';
 }else{
  html+='<div class="card"><div class="hd"><h2>Personal Information</h2>'+
   '<button type="button" class="btn pri" id="profileEdit">Edit Profile</button></div>'+
   '<div class="g2" style="margin-top:18px">'+
   '<div><div class="crumb">First name</div><b>'+settingEsc(d.first_name||"—")+'</b></div>'+
   '<div><div class="crumb">Last name</div><b>'+settingEsc(d.last_name||"—")+'</b></div>'+
   '<div><div class="crumb">Email address</div><b>'+settingEsc(d.email||"—")+'</b></div>'+
   '<div><div class="crumb">Date of birth</div><b>'+settingEsc(d.birth_date||"—")+'</b></div>'+
   '<div><div class="crumb">Age</div><b>'+(d.age==null?"—":settingEsc(d.age)+" years")+'</b></div>'+
   '<div><div class="crumb">Location</div><b>'+settingEsc(d.location||"—")+'</b></div>'+
   '</div><div style="margin-top:16px"><div class="crumb">About me</div>'+
   '<p>'+settingEsc(d.bio||"No profile description added.")+'</p></div></div>'; 
 }
 return html+'</div>';
}

function bindProfilePage(){
 if(!myProfileData){
  $("pg").innerHTML='<div class="page"><h1>Profile</h1><p class="crumb">Loading your profile…</p></div>';
  profileRequest("get_my_profile",{},false).then(function(data){
   myProfileData=data;
   myProfileEditing=false;
   $("pg").innerHTML=profileHTML(data,false);
   bindProfilePage();
  }).catch(function(error){
   console.error(error);
   $("pg").innerHTML='<div class="page"><h1>Profile</h1><p class="crumb">Could not load your profile: '+settingEsc(error.message)+'</p><button class="btn" id="profileRetry">Retry</button></div>';
   var retry=$("profileRetry");
   if(retry)retry.onclick=function(){bindProfilePage()};
  });
  return;
 }

 $("profileBack").onclick=function(){
  myProfileData=null;
  go(role==="super"?"sa:Dashboard":"main:Dashboard");
 };

 if(myProfileEditing){
  $("profileCancel").onclick=function(){
   myProfileEditing=false;
   $("pg").innerHTML=profileHTML(myProfileData,false);
   bindProfilePage();
  };
  $("profileSave").onclick=function(){
   var first=$("profileFirst").value.trim();
   if(!first){toast("First name is required.");return}
   var button=$("profileSave");
   button.disabled=true;
   profileRequest("update_my_profile",{
    first_name:first,
    last_name:$("profileLast").value,
    birth_date:$("profileBirth").value,
    location:$("profileLocation").value,
    bio:$("profileBio").value
   },true).then(function(data){
    myProfileData=data;
    myProfileEditing=false;
    $("pg").innerHTML=profileHTML(data,false);
    bindProfilePage();
    toast("Profile updated successfully.");
   }).catch(function(error){
    console.error(error);
    toast(error.message||"Could not update profile.");
    button.disabled=false;
   });
  };
 }else{
  $("profileEdit").onclick=function(){
   myProfileEditing=true;
   $("pg").innerHTML=profileHTML(myProfileData,true);
   bindProfilePage();
  };
  var photo=$("profilePhoto");
  if(photo)photo.onchange=function(){
   var file=this.files&&this.files[0];
   if(!file)return;
   if(["image/png","image/jpeg","image/webp"].indexOf(file.type)===-1){
    toast("Choose a PNG, JPG or WEBP image.");
    this.value="";
    return;
   }
   if(file.size>4*1024*1024){
    toast("Profile photo must be smaller than 4 MB.");
    this.value="";
    return;
   }
   var form=new FormData();
   form.append("file",file);
   form.append("doctype","User");
   form.append("docname",myProfileData.email);
   form.append("fieldname","user_image");
   form.append("is_private","0");
   fetch("/api/method/upload_file",{
    method:"POST",
    credentials:"same-origin",
    headers:{"X-Frappe-CSRF-Token":frappe.csrf_token},
    body:form
   }).then(function(response){
    return response.json().then(function(data){
     if(!response.ok||data.exc||data.exception)
      throw new Error("Profile photo upload failed.");
     return data.message;
    });
   }).then(function(){
    myProfileData=null;
    bindProfilePage();
    toast("Profile photo updated.");
   }).catch(function(error){
    console.error(error);
    toast(error.message||"Could not upload profile photo.");
   });
  };
 }
}


function securityHTML(){
 return '<div class="page" style="max-width:900px;margin:20px auto">'+
  '<button type="button" class="btn" id="securityBack">← Back</button>'+
  '<div style="margin:22px 0"><h1 style="margin:0">Security & Privacy</h1>'+
  '<p class="crumb">Manage your password and account security.</p></div>'+
  '<div class="card" style="margin-bottom:18px">'+
   '<h2>Change Password</h2>'+
   '<p class="crumb">Choose a strong password that you do not use elsewhere.</p>'+
   '<div style="display:grid;gap:14px;max-width:560px;margin-top:18px">'+
    '<label>Current password<div style="display:flex;gap:8px"><input class="in" id="securityCurrent" type="password" autocomplete="current-password" style="flex:1"><button type="button" class="btn" data-password-toggle="securityCurrent">Show</button></div></label>'+
    '<label>New password<div style="display:flex;gap:8px"><input class="in" id="securityNew" type="password" autocomplete="new-password" style="flex:1"><button type="button" class="btn" data-password-toggle="securityNew">Show</button></div></label>'+
    '<p class="crumb" id="securityStrength">Use at least 12 characters for a stronger password.</p>'+
    '<label>Confirm new password<div style="display:flex;gap:8px"><input class="in" id="securityConfirm" type="password" autocomplete="new-password" style="flex:1"><button type="button" class="btn" data-password-toggle="securityConfirm">Show</button></div></label>'+
    '<p class="crumb" id="securityMatch">Enter and confirm your new password.</p>'+
    '<div><button type="button" class="btn pri" id="securityChange" disabled>Change Password</button></div>'+
   '</div>'+
  '</div>'+
  '<div class="card" style="border:1px solid #f2a36b">'+
   '<h2 style="color:#c2410c">Delete My Account</h2>'+
   '<div style="background:#fff7ed;border:1px solid #fed7aa;border-radius:9px;padding:14px;margin:14px 0;color:#7c2d12">'+
    '<b>This action is permanent.</b><p style="margin:6px 0 0">Deleting your account may permanently remove your access and personal account data. This action cannot be undone.</p>'+
   '</div>'+
   '<div style="display:grid;gap:14px;max-width:560px">'+
    '<label>Current password<div style="display:flex;gap:8px"><input class="in" id="deletePassword" type="password" autocomplete="current-password" style="flex:1"><button type="button" class="btn" data-password-toggle="deletePassword">Show</button></div></label>'+
    '<label>Type <b>delete my account</b> to confirm<input class="in" id="deletePhrase" type="text" autocomplete="off" placeholder="delete my account" style="margin-top:6px"></label>'+
    '<p class="crumb" id="deleteMatch">The confirmation must match exactly, including lowercase letters.</p>'+
    '<div><button type="button" class="btn" id="deleteAccount" disabled style="background:#b91c1c;color:white;border-color:#b91c1c">Delete My Account</button></div>'+
   '</div>'+
  '</div>'+
 '</div>';
}

function bindSecurityPage(){
 var $current=$("securityCurrent"),$new=$("securityNew"),$confirm=$("securityConfirm");
 var $change=$("securityChange"),$deletePassword=$("deletePassword"),$phrase=$("deletePhrase"),$delete=$("deleteAccount");
 $("securityBack").onclick=function(){go(role==="super"?"sa:Dashboard":"main:Dashboard")};

 [].forEach.call(document.querySelectorAll("[data-password-toggle]"),function(button){
  button.onclick=function(){
   var field=$(button.dataset.passwordToggle);
   if(!field)return;
   field.type=field.type==="password"?"text":"password";
   button.textContent=field.type==="password"?"Show":"Hide";
  };
 });

 function refresh(){
  var strong=$new.value.length>=12;
  $("securityStrength").textContent=strong?
   "Good length. Make sure your password is unique.":
   "Use at least 12 characters for a stronger password.";
  var matches=$new.value.length>0&&$new.value===$confirm.value;
  $("securityMatch").textContent=!$confirm.value?"Enter and confirm your new password.":matches?"Passwords match.":"Passwords do not match.";
  $change.disabled=!$current.value||!strong||!matches;
  var exact=$phrase.value==="delete my account";
  $("deleteMatch").textContent=exact?"Confirmation phrase matches.":"The confirmation must match exactly: delete my account";
  $delete.disabled=!$deletePassword.value||!exact;
 }
 [$current,$new,$confirm,$deletePassword,$phrase].forEach(function(field){
  field.addEventListener("input",refresh);
 });
 $change.onclick=function(){
  toast("Backend connection is planned for tomorrow. Your password has not been changed.");
 };
 $delete.onclick=function(){
  toast("Backend connection is planned for tomorrow. Your account has not been deleted.");
 };
 refresh();
}

function show(){
 var p=cur.split(":"),h;
 if(cur==="sa:Settings")h=SET_SUPER();else if(cur==="main:Settings")h=SET(false);else if(cur==="sa:Dashboard")h=SAD();else if(cur==="sa:Tenants")h=TEN();else if(cur==="sa:Plans")h=PLN();else if(cur==="sa:Billing")h=BILL();else if(cur==="sa:Sector packs")h=PCK();else if(cur==="sa:Usage and storage")h=USE();else if(cur==="sa:Backups")h=BACKUPS();else if(cur==="sa:Support requests")h=SUPPORT_REQUESTS();else if(cur==="sa:Announcements")h=ANNOUNCEMENTS();else if(cur==="sa:Platform team")h=PLATFORM_TEAM();else if(cur==="sa:System health")h=SYSTEM_HEALTH();
 else if(cur==="main:Dashboard")h=SD(SUB);else if(p[0]==="sec")h=p[2]==="Dashboard"?SD(p[1]):MOD(p[1],p[2]);
 else if(cur==="main:Users")h=USR();else if(cur==="main:Workflow & Approvals")h=WF();else if(cur==="main:Subscription & usage")h=SUBS();else if(cur==="main:Chat")h=CHAT();else if(cur==="profile:Me")h="";else if(cur==="security:Privacy")h=securityHTML();else if(cur==="help:Guide")h=HELP();else h=GEN(p[p.length-1]);
 $("pg").innerHTML=h;if(cur==="profile:Me")bindProfilePage();if(cur==="security:Privacy")bindSecurityPage();if(cur==="sa:Billing")loadBilling();if(cur==="sa:Settings")bindSuperSettingsPage();else if(cur==="main:Settings")bindSettingsPage(false);
 if(cur==="main:Chat")initChat();
 [].forEach.call(nav.querySelectorAll("a[data-i]"),function(a){a.classList.toggle("on",a.dataset.i===cur)});
 if(cur==="sa:Tenants"){$("ts").oninput=function(){tq=this.value;flt()};$("so").onchange=function(){tsort=this.value;show()};$("pg").ondblclick=function(e){var card=e.target.closest(".tenant-stat[data-status-filter]");if(card){tstatus=card.dataset.statusFilter;flt()}};flt()}
}
function go(i){
 cur=i;
 show();
 if(i==="main:Chat"||i==="app:Notifications"){
  [].forEach.call(nav.querySelectorAll("details"),function(d){
   var s=d.querySelector("summary");
   if(s&&s.textContent.trim()==="Applications")d.open=true;
  });
 }
}
function toast(s){var t=$("t");t.textContent=s;t.style.display="block";setTimeout(function(){t.style.display="none"},2600)}
function modal(h){$("mb").innerHTML=h;$("md").classList.add("open")}
function closeM(){$("md").classList.remove("open")}

/* Close modal only when the dark backdrop itself is clicked. */
(function(){
 var overlay=$("md");
 if(!overlay)return;

 overlay.addEventListener("click",function(e){
  if(e.target===overlay){
   closeM();
  }
 });
})();

function chk(a){return '<div class="cb">'+a.map(function(s){return '<label><input type="checkbox" value="'+s+'"> '+s+'</label>'}).join("")+'</div>'}
function vals(){return [].slice.call($("mb").querySelectorAll("input:checked")).map(function(c){return c.value})}
function f(i,l,x){return '<label>'+l+'<input class="in" id="'+i+'" '+(x||"")+'></label>'}

var brandDraft={logo:"",favicon:""};

function brandFields(prefix,t){
 var logo=t&&t.logo?t.logo:"",favicon=t&&t.favicon?t.favicon:"";
 return '<div style="margin:18px 0;padding:16px;border:1px solid var(--border);border-radius:12px">'+
 '<h3 style="margin:0 0 5px">Branding</h3>'+
 '<div class="crumb" style="margin-bottom:12px">You can add or change branding now, or configure it later.</div>'+
 '<div class="g2">'+
 '<div><label>Company Logo <input class="in" type="file" id="'+prefix+'Logo" accept="image/png,image/jpeg,image/svg+xml"></label>'+
 '<div id="'+prefix+'LogoPreview" style="margin-top:8px;min-height:65px;padding:8px;background:var(--bg);border-radius:8px;display:flex;align-items:center;justify-content:center">'+
 (logo?'<img src="'+logo+'" style="max-width:150px;max-height:65px;object-fit:contain">':'<span class="crumb">No logo selected</span>')+
 '</div><button type="button" class="btn" id="clear_'+prefix+'Logo" style="margin-top:6px">Remove logo</button></div>'+
 '<div><label>Favicon <input class="in" type="file" id="'+prefix+'Favicon" accept=".ico,image/png,image/jpeg,image/svg+xml"></label>'+
 '<div id="'+prefix+'FaviconPreview" style="margin-top:8px;min-height:65px;padding:8px;background:var(--bg);border-radius:8px;display:flex;align-items:center;justify-content:center">'+
 (favicon?'<img src="'+favicon+'" style="width:32px;height:32px;object-fit:contain">':'<span class="crumb">No favicon selected</span>')+
 '</div><button type="button" class="btn" id="clear_'+prefix+'Favicon" style="margin-top:6px">Remove favicon</button></div>'+
 '</div></div>';
}

function bindBrandInputs(prefix){
 ["Logo","Favicon"].forEach(function(kind){
  var input=$(prefix+kind),key=kind.toLowerCase();
  input.onchange=function(){
   var file=this.files&&this.files[0];
   if(!file)return;
   if(!file.type.startsWith("image/")&&!(kind==="Favicon"&&file.name.toLowerCase().endsWith(".ico"))){
    toast("Please select a valid image file");this.value="";return;
   }
   if(file.size>4*1024*1024){
    toast("Image must be smaller than 4 MB");this.value="";return;
   }
   var reader=new FileReader();
   reader.onload=function(ev){
    brandDraft[key]=ev.target.result;
    $(prefix+kind+"Preview").innerHTML='<img src="'+ev.target.result+'" style="max-width:'+(kind==="Logo"?"150px":"32px")+';max-height:65px;object-fit:contain">';
   };
   reader.readAsDataURL(file);
  };
  $("clear_"+prefix+kind).onclick=function(){
   brandDraft[key]="";
   input.value="";
   $(prefix+kind+"Preview").innerHTML='<span class="crumb">No '+key+' selected</span>';
  };
 });
}

function addT(){
 var planOptions=TENANT_PLANS.map(function(p){
  return '<option value="'+p.name+'">'+p.plan_name+'</option>';
 }).join("");

 modal('<h1>Add tenant</h1><div class="crumb">Creates a tenant record. Site provisioning is a separate step.</div><br>'+
 f("f1","Business name")+
 '<div class="g2">'+
 f("f2","Subdomain",'placeholder="client or client.netryx.app"')+
 '<label>Plan<select class="in" id="f3">'+
 (planOptions||'<option value="">No active plans available</option>')+
 '</select></label>'+
 f("f4","Users (admin included)",'type="number" min="1"')+
 f("f5","Storage in GB (files and database)",'type="number" min="0.1" step="0.1"')+
 f("f6","Admin name")+
 f("f7","Admin email",'type="email"')+
 '</div>'+
 f("f8","Expiry date",'type="date"')+
 '<div class="crumb" style="margin-bottom:6px">Sectors</div>'+
 chk(SEC)+brandFields("f")+
 '<button class="btn pri" id="sv">Save tenant</button> '+
 '<button class="btn" id="cn">Cancel</button>');

 brandDraft={logo:"",favicon:""};
 bindBrandInputs("f");

 $("f3").onchange=function(){
  var selected=TENANT_PLANS.filter(function(p){
   return p.name===$("f3").value;
  })[0];

  if(selected){
   $("f4").value=selected.user_limit;
   $("f5").value=selected.storage_limit_gb;
  }
 };

 if(TENANT_PLANS.length){
  $("f3").value=TENANT_PLANS[0].name;
  $("f3").onchange();
 }
}
function addU(){
 modal('<h1>Add user</h1><div class="crumb">'+U.length+' of '+LIM+' users used</div><br><div class="g2">'+f("u1","Full name")+f("u2","Email",'type="email"')+f("u3","Phone")+f("u4","Designation")+'</div><label>Role<select class="in" id="u5"><option>Manager</option><option>Sales Head</option><option>Staff</option></select></label><div class="crumb" style="margin-bottom:6px">Panels this person can open</div>'+chk(PN)+'<button class="btn pri" id="su">Save user</button> <button class="btn" id="cn">Cancel</button>');
}
var selectedTenantIndex=0;
function detail(i){
 selectedTenantIndex=Number(i);
 var t=T[selectedTenantIndex];
 modal('<h1>'+t.n+'</h1><div class="crumb">'+t.d+'</div><table>'+[["Plan",t.p],["Sectors",t.s],["Users",t.u[0]+" of "+t.u[1]],["Storage",t.g[0]+" of "+t.g[1]+" GB"],["Admin",t.a+" ("+t.e+")"],["Expiry",t.x||"Not set"],["Status",t.st]].map(function(r){return tr(r)}).join("")+'</table><br><button class="btn pri" data-x="Open site">Open Site</button> <button class="btn" data-x="Edit tenant">Edit Tenant</button> <button class="btn" id="dt" style="background:#dc2626;color:white;border-color:#dc2626">Delete Tenant</button> <button class="btn" id="cn">Close</button>');
}
function confirmDeleteTenant(){
 if(role!=="super"){
  toast("Only Super Admin can delete tenants");
  return;
 }
 var t=T[selectedTenantIndex];
 if(!t)return;
 var safeName=String(t.n).replace(/[&<>"']/g,function(c){
  return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
 });
 modal('<h2>Delete tenant?</h2>'+
 '<p>Are you sure you want to delete <b>'+safeName+'</b>?</p>'+
 '<p style="color:#dc2626">This permanently deletes the central tenant record. It does not delete a separately provisioned tenant site.</p>'+
 '<button class="btn" id="cancelDelete">Cancel</button> '+
 '<button class="btn" id="confirmDelete" style="background:#dc2626;color:white;border-color:#dc2626">Delete Permanently</button>');
}
function editT(){
 var current=T[selectedTenantIndex];
 if(!current)return;

 modal('<h2>Loading tenant details...</h2>');

 tenantRequest("get_tenant",{name:current.id},false)
  .then(function(result){
   if(!result.success||!result.data){
    throw new Error(result.message||"Could not load tenant details");
   }

   var data=result.data;
   var t=T[selectedTenantIndex];

   t.s=(data.sectors||[]).filter(function(x){
    return Number(x.enabled)===1;
   }).map(function(x){return x.sector_name;}).join(", ");
   t.logo=data.company_logo||"";
   t.favicon=data.favicon||"";
   t.p=data.plan;
   t.u=[data.active_users,data.user_limit];
   t.g=[data.used_storage_gb,data.storage_limit_gb];
   t.a=data.admin_name;
   t.e=data.admin_email;
   t.x=data.expiry_date||"";
   t.st=data.status;

   var planOptions=TENANT_PLANS.map(function(plan){
    return '<option value="'+plan.name+'"'+
     (plan.name===data.plan?' selected':'')+'>'+
     plan.plan_name+'</option>';
   }).join("");

   modal('<h1>Edit Tenant</h1><div class="crumb">Update this tenant\'s details</div><br>'+
    '<div class="g2">'+
    f("e1","Business name",'value="'+data.tenant_name+'"')+
    f("e2","Web address",'value="'+data.subdomain+'.netryx.app"')+
    '<label>Plan<select class="in" id="e4">'+planOptions+'</select></label>'+
    f("e5","Expiry date",'type="date" value="'+(data.expiry_date||'')+'"')+
    '<label>Status<select class="in" id="e6">'+
    ["Active","Pending","Suspended","Expired"].map(function(x){
     return '<option'+(x===data.status?' selected':'')+'>'+x+'</option>';
    }).join("")+'</select></label>'+
    f("e7","Users currently used",'type="number" min="0" value="'+data.active_users+'"')+
    f("e8","User limit",'type="number" min="1" value="'+data.user_limit+'"')+
    f("e9","Storage currently used (GB)",'type="number" min="0" step="0.1" value="'+data.used_storage_gb+'"')+
    f("e10","Storage limit (GB)",'type="number" min="0.1" step="0.1" value="'+data.storage_limit_gb+'"')+
    f("e11","Admin name",'value="'+data.admin_name+'"')+
    f("e12","Admin email",'type="email" value="'+data.admin_email+'"')+
    '</div><div class="crumb" style="margin:12px 0 6px">Enabled sectors</div>'+
    chk(SEC)+brandFields("e",t)+
    '<button class="btn pri" id="etsv">Save Changes</button> '+
    '<button class="btn" id="cn">Cancel</button>');

   var selected=(data.sectors||[]).filter(function(x){
    return Number(x.enabled)===1;
   }).map(function(x){return x.sector_name;});

   [].forEach.call($("mb").querySelectorAll('input[type="checkbox"]'),function(box){
    box.checked=selected.indexOf(box.value)!==-1;
   });

   brandDraft={logo:data.company_logo||"",favicon:data.favicon||""};
   bindBrandInputs("e");
  })
  .catch(function(error){
   console.error("Tenant detail load error:",error);
   modal('<h2>Could not load tenant details</h2><p>'+error.message+'</p>'+
    '<button class="btn" id="cn">Close</button>');
  });
}

$("mb").onclick=function(e){var i=e.target.id,x=e.target.dataset.x;
 if(i==="cn")closeM();
 else if(i==="dt")confirmDeleteTenant();
 else if(i==="cancelDelete")detail(selectedTenantIndex);
 else if(i==="confirmDelete"){
  if(role!=="super"){toast("Only Super Admin can delete tenants");return}
  var t=T[selectedTenantIndex];
  if(!t)return;
  var deletedName=t.n;
  var deleteButton=$("confirmDelete");
  deleteButton.disabled=true;
  deleteButton.textContent="Deleting...";

  tenantRequest("delete_tenant",{name:t.id},true)
   .then(function(result){
    if(!result||!result.success){
     throw new Error(result&&result.message||"Tenant deletion failed");
    }
    return loadTenantData();
   })
   .then(function(){
    selectedTenantIndex=0;
    tsort="new";
    tq="";
    cur="sa:Tenants";
    closeM();
    show();
    toast(deletedName+" deleted successfully");
   })
   .catch(function(error){
    console.error("Tenant deletion error:",error);
    deleteButton.disabled=false;
    deleteButton.textContent="Delete Permanently";
    toast(error.message||"Could not delete tenant");
   });
 }
 else if(x==="Edit tenant")editT();
 else if(x)toast(x+" connects when provisioning is built");
 else if(i==="etsv"){
  var t=T[selectedTenantIndex];
  var n=$("e1").value.trim();
  var m=$("e12").value.trim();
  var sub=$("e2").value.trim().toLowerCase()
   .replace(/^https?:\/\//,"").split("/")[0]
   .replace(/\.netryx\.app$/,"");
  var userLimit=Number($("e8").value);
  var activeUsers=Number($("e7").value);
  var storageLimit=Number($("e10").value);
  var usedStorage=Number($("e9").value);
  var plan=$("e4").value;
  var status=$("e6").value;
  var sectors=vals().map(function(x){
   return {sector_name:x,enabled:1};
  });

  if(!n||!m||!sub||!$("e11").value.trim()||!plan){
   toast("Complete all required tenant details");return;
  }
  if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(m)){
   toast("Enter a valid admin email");return;
  }
  if(!/^[a-z0-9-]+$/.test(sub)||sub.length>63||
     sub.charAt(0)==="-"||sub.charAt(sub.length-1)==="-"){
   toast("Enter a valid subdomain");return;
  }
  if(!Number.isFinite(userLimit)||!Number.isFinite(activeUsers)||
     !Number.isFinite(storageLimit)||!Number.isFinite(usedStorage)||
     userLimit<1||activeUsers<0||activeUsers>userLimit||
     storageLimit<=0||usedStorage<0||usedStorage>storageLimit){
   toast("Check user and storage limits");return;
  }

  var selectedPlan=TENANT_PLANS.filter(function(p){return p.name===plan})[0];
  if(!selectedPlan){toast("Select a valid plan");return}
  if(sectors.length>(selectedPlan.sector_limit||0)){
   toast("Selected sectors exceed this plan's sector limit");return;
  }

  var oldStatus=t.st;
  var payload={
   tenant_name:n,
   subdomain:sub,
   plan:plan,
   expiry_date:$("e5").value||null,
   active_users:activeUsers,
   user_limit:userLimit,
   used_storage_gb:usedStorage,
   storage_limit_gb:storageLimit,
   admin_name:$("e11").value.trim(),
   admin_email:m,
   sectors:sectors,
   company_logo:brandDraft.logo,
   favicon:brandDraft.favicon
  };

  var saveButton=$("etsv");
  saveButton.disabled=true;
  saveButton.textContent="Saving...";

  tenantRequest("update_tenant",{name:t.id,payload:payload},true)
   .then(function(result){
    if(!result||!result.success){
     throw new Error(result&&result.message||"Tenant update failed");
    }
    if(status!==oldStatus){
     return tenantRequest("change_tenant_status",{
      name:t.id,status:status
     },true);
    }
    return result;
   })
   .then(function(result){
    if(!result||!result.success){
     throw new Error(result&&result.message||"Status update failed");
    }
    return loadTenantData();
   })
   .then(function(){
    closeM();
    show();
    detail(selectedTenantIndex);
    toast("Tenant details saved successfully");
   })
   .catch(function(error){
    console.error("Tenant save error:",error);
    saveButton.disabled=false;
    saveButton.textContent="Save Changes";
    toast(error.message||"Could not save tenant details");
   });
 }
 else if(i==="sv"){
  var n=$("f1").value.trim();
  var m=$("f7").value.trim();
  var sub=$("f2").value.trim().toLowerCase()
    .replace(/^https?:\/\//,"")
    .split("/")[0]
    .replace(/\.netryx\.app$/,"");
  var plan=$("f3").value;
  var userLimit=Number($("f4").value);
  var storageLimit=Number($("f5").value);
  var adminName=$("f6").value.trim();
  var sectors=vals();

  var selectedPlan=TENANT_PLANS.filter(function(p){
    return p.name===plan;
  })[0];

  if(!n||!m||!sub||!adminName||!plan){
    toast("Complete all required tenant details");
    return;
  }

  if(sub.length>63||!/^[a-z0-9-]+$/.test(sub)||sub.charAt(0)==="-"||sub.charAt(sub.length-1)==="-"){
    toast("Enter a valid subdomain");
    return;
  }

  if(!Number.isInteger(userLimit)||userLimit<1||
     !Number.isFinite(storageLimit)||storageLimit<=0){
    toast("Enter valid user and storage limits");
    return;
  }

  if(!selectedPlan){
    toast("Please select an active plan");
    return;
  }

  if(!sectors.length){
    toast("Select at least one sector");
    return;
  }

  if(sectors.length>selectedPlan.sector_limit){
    toast("Selected plan allows only "+selectedPlan.sector_limit+" sector(s)");
    return;
  }

  var payload={
    tenant_name:n,
    subdomain:sub,
    admin_name:adminName,
    admin_email:m,
    plan:plan,
    user_limit:userLimit,
    active_users:0,
    storage_limit_gb:storageLimit,
    used_storage_gb:0,
    expiry_date:$("f8").value||null,
    status:"Pending",
    sectors:sectors.map(function(sector){
      return {sector_name:sector,enabled:1};
    }),
    company_logo:brandDraft.logo,
    favicon:brandDraft.favicon
  };

  var saveButton=$("sv");
  saveButton.disabled=true;
  saveButton.textContent="Saving...";

  tenantRequest("create_tenant",{payload:payload},true)
   .then(function(result){
    if(!result.success||!result.data){
      throw new Error(result.message||"Tenant creation failed");
    }

    var row=result.data;

    T.unshift({
      id:row.name,
      n:row.tenant_name,
      d:row.subdomain+".netryx.app",
      p:row.plan,
      s:sectors.join(", "),
      u:[row.active_users,row.user_limit],
      g:[row.used_storage_gb,row.storage_limit_gb],
      a:row.admin_name,
      e:row.admin_email,
      x:row.expiry_date||"",
      st:row.status,
      c:++seq
    });

    closeM();
    tsort="new";
    tq="";
    cur="sa:Tenants";
    show();
    toast("Tenant created successfully");
   })
   .catch(function(error){
    console.error("Tenant creation error:",error);
    toast(error.message||"Could not create tenant");
    if($("sv")){
      $("sv").disabled=false;
      $("sv").textContent="Save tenant";
    }
   });
}

 else if(i==="su"){var n=$("u1").value.trim(),m=$("u2").value.trim();
  if(!n||!m){toast("Enter name and email");return}
  if(U.length>=LIM){toast("User limit reached. Upgrade the plan or add users.");return}
  U.push({n:n,e:m,r:$("u5").value,ph:$("u3").value,ds:$("u4").value,p:vals()});closeM();toast("User added");show()}};

document.addEventListener("click",function(e){
 var btn=e.target.closest("[data-plan-action]");
 if(!btn)return;

 var action=btn.dataset.planAction;
 var name=btn.dataset.plan;

 if(action==="edit"){
  editingPlanName=name;
  addingNewPlan=false;
  show();
  return;
 }

if(action==="add"){
  editingPlanName=null;
  addingNewPlan=true;
  modal(planEditorRow("",{
    description:"",
    users:3,
    storage:2,
    sectors:1,
    chat:false,
    monthly:299,
    quarterly:852,
    halfYearly:1615,
    yearly:3050,
    active:true
  }));
  return;
}
if(action==="cancel"){
  var wasAdding=addingNewPlan;
  editingPlanName=null;
  addingNewPlan=false;

  if(wasAdding){
    closeM();
  }else{
    show();
  }
  return;
}
if(action==="delete"){
  if(!name)return;

  var assigned=T.filter(function(t){
    return t.p===name;
  }).length;

  if(assigned>0){
    toast("Cannot delete this plan. "+assigned+" tenant(s) are using it.");
    return;
  }

  if(!window.confirm("Are you sure you want to delete the "+name+" plan?")){
    return;
  }

  delete PLAN_CONFIG[name];
  delete PL[name];

  editingPlanName=null;
  addingNewPlan=false;

  closeM();
  show();
  toast("Plan deleted successfully");
  return;
}
 if(action==="save"||action==="save-new"){
  var newName=$("pe_name").value.trim();
  var description=$("pe_desc").value.trim();
  var users=$("pe_users").value.trim();
  var storage=$("pe_storage").value.trim();
  var sectors=$("pe_sectors").value.trim();

  var prices={};
  ["monthly","quarterly","halfYearly","yearly"].forEach(function(k){
   var value=$("pe_"+k).value.trim();
   prices[k]=value===""?null:Number(value);
  });

  if(!newName||!description||!users||!storage||!sectors){
   toast("Please complete all required fields");
   return;
  }

  if(action==="save-new"&&PLAN_CONFIG[newName]){
   toast("A plan with this name already exists");
   return;
  }

  if([users,storage,sectors].some(function(v){
   return v!=="Custom"&&(!Number.isFinite(Number(v))||Number(v)<0);
  })){
   toast("Enter valid plan limits");
   return;
  }

  if(Object.keys(prices).some(function(k){
   return prices[k]!==null&&(!Number.isFinite(prices[k])||prices[k]<0);
  })){
   toast("Enter valid subscription prices");
   return;
  }

  var config={
   description:description,
   users:users==="Custom"?"Custom":Number(users),
   storage:storage==="Custom"?"Custom":Number(storage),
   sectors:sectors==="Custom"?"Custom":Number(sectors),
   chat:$("pe_chat").value==="true",
   monthly:prices.monthly,
   quarterly:prices.quarterly,
   halfYearly:prices.halfYearly,
   yearly:prices.yearly,
   active:$("pe_active").value==="true"
  };

  PLAN_CONFIG[newName]=config;

  PL[newName]=[
   config.users==="Custom"?"":config.users,
   config.storage==="Custom"?"":config.storage
  ];

  if(action==="save-new"){
  closeM();
}

editingPlanName=null;
addingNewPlan=false;
show();
toast("Plan saved successfully in demo session");
 }
});

var editingAddonIndex = null;

document.addEventListener("click", function(e){
 var btn = e.target.closest("[data-addon-action]");
 if(!btn) return;

 var action = btn.dataset.addonAction;
 var index = Number(btn.dataset.addon);

 if(action === "add"){
  editingAddonIndex = null;
  modal(
   '<h1>Add New Add-on</h1>'+
   '<br><label>Add-on Name<input class="in" id="ae_name"></label><br>'+
   '<label>Unit<input class="in" id="ae_unit"></label><br>'+
   '<label>Price (INR)<input class="in" id="ae_price" type="number" min="0"></label><br>'+
   '<label>Available for<input class="in" id="ae_availability"></label><br>'+
   '<button class="btn pri" id="ae_save">Save Add-on</button> '+
   '<button class="btn" id="ae_cancel">Cancel</button>'
  );
  return;
 }

 if(action === "edit"){
  var a = PLAN_ADDONS[index];
  if(!a) return;

  editingAddonIndex = index;

  modal(
   '<h1>Edit Add-on</h1>'+
   '<br><label>Add-on Name<input class="in" id="ae_name" value="'+a.name+'"></label><br>'+
   '<label>Unit<input class="in" id="ae_unit" value="'+a.unit+'"></label><br>'+
   '<label>Price (INR)<input class="in" id="ae_price" type="number" min="0" value="'+a.price+'"></label><br>'+
   '<label>Available for<input class="in" id="ae_availability" value="'+a.availability+'"></label><br>'+
   '<button class="btn pri" id="ae_save">Update Add-on</button> '+
   '<button class="btn" id="ae_cancel">Cancel</button>'
  );
  return;
 }

 if(action === "delete"){
  if(!PLAN_ADDONS[index]) return;

  if(!window.confirm("Delete this add-on?")) return;

  PLAN_ADDONS.splice(index,1);
  show();
  toast("Add-on deleted");
 }
});

document.addEventListener("click", function(e){
 if(e.target.id === "ae_cancel"){
  closeM();
  return;
 }

 if(e.target.id === "ae_save"){
  var name = $("ae_name").value.trim();
  var unit = $("ae_unit").value.trim();
  var price = $("ae_price").value.trim();
  var availability = $("ae_availability").value.trim();

  if(!name || !unit || !price || !availability){
   toast("Please complete all fields");
   return;
  }

  if(!Number.isFinite(Number(price)) || Number(price)<0){
   toast("Enter a valid price");
   return;
  }

  var addon = {
   name:name,
   unit:unit,
   price:Number(price),
   availability:availability
  };

  if(editingAddonIndex === null){
   PLAN_ADDONS.push(addon);
  }else{
   PLAN_ADDONS[editingAddonIndex] = addon;
  }

  editingAddonIndex = null;
  closeM();
  show();
  toast("Add-on saved successfully");
 }
});
function home(){cur=role==="super"?"sa:Dashboard":"main:Dashboard"}
function redo(){build();show()}
nav.onclick=function(e){var a=e.target.closest("a");if(!a)return;e.preventDefault();if(a.dataset.i)go(a.dataset.i);else if(a.dataset.t)toast(a.dataset.t+" connects later")};

var sidebar=$("netryxSidebar"),sidebarBackdrop=$("sidebarBackdrop");
var mobileSidebarOpen=$("mobileSidebarOpen"),sidebarCollapse=$("sidebarCollapse");
function isMobileSidebar(){return window.innerWidth<=1000}
function closeMobileSidebar(){
 sidebar.classList.remove("mobile-open");
 sidebarBackdrop.classList.remove("visible");
 document.body.classList.remove("sidebar-open");
}
function applySidebarMode(){
 if(isMobileSidebar()){
  sidebar.classList.remove("collapsed");
  closeMobileSidebar();
 }else{
  closeMobileSidebar();
  sidebar.classList.toggle("collapsed",localStorage.getItem("netryxSidebarCollapsed")==="1");
 }
}
sidebarCollapse.onclick=function(){
 if(isMobileSidebar())return;
 sidebar.classList.toggle("collapsed");
 localStorage.setItem("netryxSidebarCollapsed",sidebar.classList.contains("collapsed")?"1":"0");
};
mobileSidebarOpen.onclick=function(){
 sidebar.classList.add("mobile-open");
 sidebarBackdrop.classList.add("visible");
 document.body.classList.add("sidebar-open");
};
sidebarBackdrop.onclick=closeMobileSidebar;
nav.addEventListener("click",function(e){
 if(isMobileSidebar()&&e.target.closest("a"))closeMobileSidebar();
 if(!isMobileSidebar()&&sidebar.classList.contains("collapsed")&&e.target.closest("summary")){
  sidebar.classList.remove("collapsed");
  localStorage.setItem("netryxSidebarCollapsed","0");
 }
});
window.addEventListener("resize",applySidebarMode);
applySidebarMode();

nav.addEventListener("toggle",function(e){var d=e.target;if(q.value||!d.dataset||!d.dataset.s||!d.open)return;openS=d.dataset.s;[].forEach.call(nav.querySelectorAll("details[data-s]"),function(x){if(x!==d)x.open=false})},true);
$("pg").onclick=function(e){var r=e.target.closest("tr[data-i]"),id=e.target.id;
 if(r)detail(r.dataset.i);else if(id==="ad")addT();else if(id==="au")addU();else if(id==="va"||id==="saPending")go("sa:Tenants");else if(id==="upg")toast("Upgrade opens once billing is connected")};
$("rl").onchange=function(){role=this.value;home();redo()};
$("ds").onchange=function(){SUB=this.value;openS=SUB;cur="main:Dashboard";redo()};
q.oninput=function(){var v=q.value.trim().toLowerCase();
 if(!v){redo();return}
 nav.querySelectorAll("details").forEach(function(d){var n=0;d.querySelectorAll("a").forEach(function(a){var m=a.dataset.k.indexOf(v)>-1;a.style.display=m?"":"none";if(m)n++});d.style.display=n?"":"none";d.open=n>0});
 nav.querySelectorAll(":scope>a").forEach(function(a){a.style.display=a.dataset.k.indexOf(v)>-1?"":"none"})};
document.onkeydown=function(e){if((e.ctrlKey||e.metaKey)&&e.key==="k"){e.preventDefault();q.focus()}};
function closeD(){["qm","msm","nm","pm"].forEach(function(i){$(i).classList.remove("open")})}
function dd(i,e){e.stopPropagation();var o=$(i).classList.contains("open");closeD();if(!o)$(i).classList.add("open")}
$("qc").onclick=function(e){dd("qm",e)};$("ms").onclick=function(e){e.stopPropagation();go("main:Chat")};$("bl").onclick=function(e){e.stopPropagation();go("app:Notifications")};$("pb").onclick=function(e){dd("pm",e)};
document.onclick=closeD;
$("msm").innerHTML='<a>Riya: Quotation approved</a><a>Arjun: Please check the booking</a>';
$("nm").innerHTML='<a>New tenant request: FinPro Solutions</a><a>Storage at 80%: Sunrise Travels</a><a>Approval pending: Expense Approval</a>';
$("qm").onclick=function(e){var t=e.target.textContent;if(e.target.tagName!=="A")return;if(t==="New tenant")addT();else if(t==="New user")addU();else toast(t+" opens once this screen is connected")};
$("pm").onclick=function(e){
 var a=e.target.closest("a");if(!a)return;
 var action=a.dataset.t;
 if(action==="App Settings"){
  if(role==="super"){go("sa:Settings");closeD()}
  else toast("App Settings is managed by the tenant Admin")
 }else if(action==="Security & Privacy"){
  go("security:Privacy");closeD()
 }else if(action==="Help Guide"){
  if(role==="super"){go("help:Guide");closeD()}
  else toast("Help Guide is not connected for this role yet")
 }else if(action==="Profile"){
  myProfileData=null;myProfileEditing=false;go("profile:Me");closeD()
 }else if(action==="Sign Out"){
  window.location.href="/api/method/logout";
 }
};
$("th").onclick=function(){var h=document.documentElement;h.dataset.theme=h.dataset.theme==="dark"?"light":"dark"};
$("fs").onclick=function(){document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()};
$("up").onclick=function(e){e.preventDefault();toast("Upgrade opens once billing is connected")};
$("th").innerHTML=ic('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5"/>');
$("fs").innerHTML=ic('<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>');
$("ms").innerHTML=ic('<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.4A8 8 0 1 1 21 12z"/>')+'<i class="dot"></i>';
$("bl").innerHTML=ic('<path d="M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 0 0 4 0"/>')+'<i class="dot"></i>';
$("ds").innerHTML=SEC.map(function(s){return '<option value="'+s+'">'+s+'</option>'}).join("");$("ds").value=SUB;
loadTenantData().then(function(){
 ro();
 build();
 show();
}).catch(function(error){
 console.error("Netryx tenant loading error:",error);
 toast("Could not load tenant data. Please refresh.");
 ro();
 build();
 show();
});
