==============================================================================
1. EVERY PROPERTY, EVERY DATABASE — how it is stored
==============================================================================

### Logbook  (23 properties)
    storage: {'status': 1, 'date': 1, 'formula': 6, 'relation': 5, 'select': 4, 'unique_id': 1, 'rich_text': 3, 'number': 1, 'title': 1}
  Access           select      Shared | Private | Sealed
  Amount           formula     if(prop("Type") == "Money", toNumber(last(split(prop("Name"), "|"))), 0)  
  Area             relation    {"synced_property_name": "Events", "synced_property_id": "%7Dv%3EX"}
  Date             date        
  Distilled Into   relation    {"synced_property_name": "Drawn From", "synced_property_id": "uPD_"}
  Duration         formula     round(dateBetween({{notion:block_property:BzKF:a1769af1-3ab6-4f77-bbd0-57f920c62311:17158553-ffac-46ed-b0d2-28af8e3a63d0}}.dateEnd(), {{notion:block_p
  Evidences        relation    {"synced_property_name": "Logs", "synced_property_id": "AfFr"}
  ID               unique_id   
  Involves         relation    {"synced_property_name": "Subject Of", "synced_property_id": "VGk%3A"}
  Key              rich_text   
  Month Label      formula     formatDate({{notion:block_property:BzKF:a1769af1-3ab6-4f77-bbd0-57f920c62311:17158553-ffac-46ed-b0d2-28af8e3a63d0}}, "YYYY-MM")  
  Name             title       
  Period           formula     if(empty(prop("Date")), "", formatDate(dateStart(prop("Date")), "GGGG-[W]WW"))  
  Quarter Label    formula     formatDate({{notion:block_property:BzKF:a1769af1-3ab6-4f77-bbd0-57f920c62311:17158553-ffac-46ed-b0d2-28af8e3a63d0}}, "YYYY") + "-Q" + format(ceil(toNu
  Source           select      Me | Agent | Calendar | Import | Legacy
  Status           status      Captured | Filed | Void
  Stream           relation    {"synced_property_name": "Events", "synced_property_id": "g%3B%7DY"}
  Subtype          rich_text   
  Summary          rich_text   
  Type             select      Activity | Diet | Body | Mind | Money | Interaction | System | Work
  Unit             select      INR | USD | kcal | min | hours | score 1-5 | kg | mg | count
  Value            number      
  Week Label       formula     formatDate({{notion:block_property:BzKF:a1769af1-3ab6-4f77-bbd0-57f920c62311:17158553-ffac-46ed-b0d2-28af8e3a63d0}}, "GGGG-[W]WW")  

### Streams  (18 properties)
    storage: {'relation': 5, 'rich_text': 3, 'unique_id': 1, 'rollup': 1, 'select': 5, 'status': 1, 'checkbox': 1, 'title': 1}
  Access           select      Shared | Private | Sealed
  Children         relation    {"synced_property_name": "Parent", "synced_property_id": "H%7Bgi"}
  Default Area     relation    {"synced_property_name": "Streams", "synced_property_id": "jYpd"}
  Events           relation    {"synced_property_name": "Stream", "synced_property_id": "otIb"}
  Expected Every   select      Daily | Weekly | Monthly | On demand
  ID               unique_id   
  Key              rich_text   
  Last Logged      rollup      {"rollup_property_name": "Date", "relation_property_name": "Events", "rollup_property_id": "BzKF", "relation_property_id": "g;}Y", "function": "latest
  Measured By      relation    {"synced_property_name": "Measures", "synced_property_id": "QCNO"}
  Name             title       
  Needs Involves   checkbox    
  Parent           relation    {"synced_property_name": "Children", "synced_property_id": "wKCm"}
  Shape            select      Interval | Point
  Status           status      Draft | Active | Retired
  Summary          rich_text   
  Type             select      Body | Diet | Mind | Activity | Work | Money | Interaction | System
  Unit             select      INR | USD | kcal | min | hours | score 1-5 | kg | mg | count
  Value Means      rich_text   

### Trajectory  (39 properties)
    storage: {'rich_text': 5, 'status': 1, 'relation': 13, 'unique_id': 1, 'select': 7, 'rollup': 1, 'date': 4, 'number': 4, 'url': 1, 'formula': 1, 'title': 1}
  Access           select      Shared | Private | Sealed
  Anchor           relation    {"synced_property_name": "Anchored", "synced_property_id": "Qw%3C%5E"}
  Anchored         relation    {"synced_property_name": "Anchor", "synced_property_id": "_eJO"}
  Area             relation    {"synced_property_name": "Work", "synced_property_id": "Cq%5CP"}
  Axis             relation    {"synced_property_name": "Strategic Rows", "synced_property_id": "bcdb"}
  Channel          select      LinkedIn | Instagram | YouTube | Substack | Newsletter | Blog | X | Podcast | Medium | Other
  Chartered        relation    {"synced_property_name": "Charter", "synced_property_id": "WT%3FB"}
  Children         relation    {"synced_property_name": "Parent", "synced_property_id": "RIwo"}
  Closed On        date        
  Current          number      
  Current Stage    number      
  Cycle            relation    {"synced_property_name": "Planned Work", "synced_property_id": "ue%3AA"}
  Cycle Key        rollup      {"rollup_property_name": "Key", "relation_property_name": "Cycle", "rollup_property_id": "QPsG", "relation_property_id": "GAnX", "function": "show_ori
  Driven By        relation    {"synced_property_name": "Drives", "synced_property_id": "%5Eg%5C%5D"}
  Due              date        
  ID               unique_id   
  Involves         relation    {"synced_property_name": "Involved In", "synced_property_id": "HXaH"}
  Key              rich_text   
  Link             url         
  Logs             relation    {"synced_property_name": "Evidences", "synced_property_id": "O%3BVO"}
  Measured On      date        
  Measures         relation    {"synced_property_name": "Measured By", "synced_property_id": "anY_"}
  Metric           rich_text   
  Name             title       
  Next Rung        number      
  Owner            select      Me | Agent
  Parent           relation    {"synced_property_name": "Children", "synced_property_id": "tJ%3CM"}
  Priority         select      P1 | P2 | P3 | P4
  Reading State    select      un-attested | proposed | confirmed | stale
  Serves           relation    {"synced_property_name": "Served By", "synced_property_id": "QVTL"}
  Stage Line       rich_text   
  Start Date       date        
  Status           status      Inbox | Backlog | Active | Paused | Done | Dropped
  Summary          rich_text   
  Target           number      
  This Week        formula     if(empty(prop("Cycle Key")), false, contains(prop("Cycle Key"), formatDate(now(), "GGGG-[W]WW")))  
  Type             select      Goal | Project | Campaign | Task | Content
  Unit             rich_text   
  Writer           select      human | compass | forge | campaigns | logbook

### Synthesis  (15 properties)
    storage: {'url': 1, 'select': 3, 'relation': 5, 'rich_text': 2, 'date': 1, 'unique_id': 1, 'status': 1, 'title': 1}
  Access           select      Shared | Private | Sealed
  Area             relation    {"synced_property_name": "Knowledge", "synced_property_id": "JMat"}
  Captured         date        
  Condenses Into   relation    {"synced_property_name": "Distilled From", "synced_property_id": "_A%7B%5D"}
  Drawn From       relation    {"synced_property_name": "Distilled Into", "synced_property_id": "zszH"}
  Drives           relation    {"synced_property_name": "Driven By", "synced_property_id": "ov%60Z"}
  ID               unique_id   
  Key              rich_text   
  Name             title       
  Referenced In    relation    {"synced_property_name": "Referenced In", "synced_property_id": "%3Bj~%3A"}
  Source           select      Me | Web Clip | Voice | Agent | Import
  Source URL       url         
  Status           status      Raw | Distilled | Applied | Archived
  Summary          rich_text   
  Type             select      Note | Insight | Reference

### Atlas  (22 properties)
    storage: {'relation': 6, 'select': 11, 'rich_text': 3, 'date': 1, 'title': 1}
  Access           select      Shared | Private | Sealed
  Area             relation    {"synced_property_name": "Entities", "synced_property_id": "%5DDWf"}
  Children         relation    {"synced_property_name": "Parent", "synced_property_id": "_mkU"}
  City             select      Noida | Janakpuri | Delhi | Greater Noida | Gurgaon | Ghaziabad | Faridabad | Meerut | Aligarh | Varanasi
  Community Type   select      Professional | Personal | Spiritual | Creative | Investment | Mastermind
  Desired Trajectory select      Deepen | Maintain | Activate | Graceful Exit | Inactive
  Involved In      relation    {"synced_property_name": "Involves", "synced_property_id": "SbGj"}
  Key              rich_text   
  Name             title       
  Networking Profile select      Key Ally | Active Collaborator | Mentor/Advisor | Protégé/Mentee | Peer/Sounding Board
  Parent           relation    {"synced_property_name": "Children", "synced_property_id": "Kr_x"}
  Professional Domain rich_text   
  Reconnect By     date        
  Referenced In    relation    {"synced_property_name": "Referenced In", "synced_property_id": "Ex%5B%7B"}
  Relationship Status select      Family Member | Mentor | Close Friend | Close Acquaintance | Coworker | Acquaintance
  Status           select      Active | Inactive | Archived
  Strategic Value  select      Core | Supporting | Peripheral
  Subject Of       relation    {"synced_property_name": "Involves", "synced_property_id": "%5CqjH"}
  Summary          rich_text   
  Timezone         select      IST | EST | PST | GMT | GST
  Touch Every      select      Weekly | Fortnightly | Monthly | Quarterly | Never
  Type             select      Person | Organization | Community | Place

### Areas  (13 properties)
    storage: {'rich_text': 2, 'relation': 7, 'select': 2, 'status': 1, 'title': 1}
  Access           select      Shared | Private | Sealed
  Charter          relation    {"synced_property_name": "Chartered", "synced_property_id": "TXqQ"}
  Entities         relation    {"synced_property_name": "Area", "synced_property_id": "jO%7BM"}
  Events           relation    {"synced_property_name": "Area", "synced_property_id": "PIjz"}
  Key              rich_text   
  Knowledge        relation    {"synced_property_name": "Area", "synced_property_id": "__%3EJ"}
  Name             title       
  Skills           relation    {"synced_property_name": "Area", "synced_property_id": "RIzV"}
  Status           status      Draft | Active | Dormant
  Streams          relation    {"synced_property_name": "Default Area", "synced_property_id": "%5DEw%60"}
  Summary          rich_text   
  Type             select      Domain | Venture
  Work             relation    {"synced_property_name": "Area", "synced_property_id": "I%7BPk"}

### Profile  (13 properties)
    storage: {'status': 1, 'unique_id': 1, 'rich_text': 2, 'relation': 4, 'multi_select': 1, 'date': 1, 'select': 2, 'title': 1}
  Access           select      Shared | Private | Sealed
  Children         relation    {"synced_property_name": "Parent", "synced_property_id": "Meaf"}
  Distilled From   relation    {"synced_property_name": "Condenses Into", "synced_property_id": "fZHu"}
  ID               unique_id   
  Key              rich_text   
  Last Updated     date        
  Name             title       
  Parent           relation    {"synced_property_name": "Children", "synced_property_id": "Y%3F%7Bo"}
  Review Cadence   select      Monthly | Quarterly | Annual | Event-driven
  Served By        relation    {"synced_property_name": "Serves", "synced_property_id": "Q%5BDR"}
  Status           status      Draft | Active | Evolving | Archived
  Summary          rich_text   
  Type             multi_select 

### Cadence  (10 properties)
    storage: {'date': 1, 'checkbox': 1, 'unique_id': 1, 'rich_text': 2, 'select': 1, 'relation': 3, 'title': 1}
  Children         relation    {"synced_property_name": "Parent", "synced_property_id": "qE%5Es"}
  Dates            date        
  ID               unique_id   
  Key              rich_text   
  Name             title       
  Parent           relation    {"synced_property_name": "Children", "synced_property_id": "fpas"}
  Planned Work     relation    {"synced_property_name": "Cycle", "synced_property_id": "GAnX"}
  Review Done      checkbox    
  Summary          rich_text   
  Type             select      Week | Month | Quarter | Year

### Skills  (18 properties)
    storage: {'rich_text': 4, 'select': 4, 'relation': 5, 'unique_id': 1, 'status': 1, 'multi_select': 1, 'date': 1, 'title': 1}
  Access           select      Shared | Private | Sealed
  Area             relation    {"synced_property_name": "Skills", "synced_property_id": "gH%7CE"}
  Children         relation    {"synced_property_name": "Parent", "synced_property_id": "iN%3AN"}
  ID               unique_id   
  Key              rich_text   
  Last Reviewed    date        
  Name             title       
  Operates On      multi_select 
  Owner            select      Me | Agent
  Parent           relation    {"synced_property_name": "Children", "synced_property_id": "Z%5D%3Fd"}
  Path             rich_text   
  Status           status      Draft | Testing | Active | Archived
  Summary          rich_text   
  Trigger          select      Queue | Schedule | Event | Request
  Type             select      Collection | Skill | Reference | Script | Template | Eval
  Used By          relation    {"synced_property_name": "Uses", "synced_property_id": "AzBU"}
  Uses             relation    {"synced_property_name": "Used By", "synced_property_id": "%7D%5BMs"}
  When to use      rich_text   

==============================================================================
2. THE CANDIDATES, MEASURED
==============================================================================

2a. Logbook.Type  —  is it a copy of Stream.Type?
   rows with a Stream:            27
   of those, Type != Stream.Type: 0  (0 after the migration)
   rows with NO Stream but a Type: 7957   <- these would go untyped if Type became a rollup

2b. Logbook.Unit  —  is it a copy of Stream.Unit?
   rows with a Unit:              997
   of those, no Stream yet:       993
   of those, Unit != Stream.Unit: 0

2c. Logbook.Status=Filed  —  is it derivable from the row?
   rows stored as Filed:           24
   rows where the formula agrees:  24/27 computable
   -> 'Filed' is a pure function of Stream + Date.end + Involves + Stream.Status

2d. Logbook.Amount (formula)  —  duplicates Value?
   Amount non-zero: 997   Value set: 996   both: 996   disagree: 829
   -> Amount parses the number back out of Name; Value is the column that holds it

2e. Logbook.Subtype  —  replaced by Stream?
   rows carrying Subtype: 996  (all Money; the money spine)
   -> the Logbook contract itself lists Subtype under Phase D retirement

2f. Logbook.Summary  —  a copy of Name?
   rows with a Summary: 7919   of which identical to Name: 6836

2g. Trajectory.Metric (text)  vs  Trajectory.Measures (relation)
   Trajectory rows with Metric or Measures: 3
     Get 10k Cashflow per month                     Metric='money:income'             Measures=['stream-money-income'] status=Active
     Create an actual relationship with the audie   Metric='interaction:connection'   Measures=['stream-interaction-connection'] status=Active
     Reactivate my LifeOS                           Metric='system:milestone'         Measures=['stream-system-milestone'] status=Active
   -> Metric names a stream in text; Measures points at it. Same fact, twice.

2h. Trajectory.Status=Active  —  derivable from 'carries a Cycle'?
   Active rows: 79   Active without a Cycle: 0   with a Cycle but not Active: 13
   -> the contract makes Active<->Cycle a rule, so one of the two is a fact

2i. Synthesis.Status=Distilled  vs  Condenses Into
   Distilled with no Condenses Into: 322
   Distilled with Condenses Into:    0
   not-Distilled but has Condenses Into: 0

2j. relations that carry nothing
   Synthesis.Drives         populated on 0/365 rows
   Trajectory.Driven By      populated on 0/1076 rows
   Logbook.Evidences      populated on 0/7984 rows
   Trajectory.Logs           populated on 0/1076 rows
   Logbook.Distilled Into populated on 0/7984 rows
   Synthesis.Drawn From     populated on 0/365 rows
