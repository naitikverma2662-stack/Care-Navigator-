"""Synthetic provider directory and clinic knowledge base. All fictional."""
PROVIDERS = [
 {"id":"p1","name":"Dr. Meera Kapoor","service":"General Physician","clinic":"Lotus Family Clinic","city":"Delhi","phone":"+91-11-5550-0101","slots":[(1,"09:30"),(2,"17:00"),(4,"10:00")]},
 {"id":"p2","name":"Dr. Imran Qureshi","service":"General Physician","clinic":"CityCare Polyclinic","city":"Delhi","phone":"+91-11-5550-0102","slots":[(2,"10:30"),(3,"15:00"),(5,"18:00")]},
 {"id":"p3","name":"Dr. Ananya Rao","service":"Dermatology","clinic":"Yamuna Skin & Dental","city":"Delhi","phone":"+91-11-5550-0140","slots":[(1,"12:00"),(3,"09:00"),(7,"16:30")]},
 {"id":"p4","name":"Dr. Vivek Malhotra","service":"Dental","clinic":"Yamuna Skin & Dental","city":"Delhi","phone":"+91-11-5550-0141","slots":[(2,"11:00"),(4,"17:30")]},
 {"id":"p5","name":"Dr. Sunita Bose","service":"Eye Care","clinic":"Vision Plus Eye Centre","city":"Noida","phone":"+91-120-555-0150","slots":[(1,"10:00"),(5,"14:00")]},
]
KB = [
 {"clinic":"Lotus Family Clinic","source":"Lotus Visit Guide","kw":"report arrive document carry id check-in","text":"Report 15 minutes before your slot at the ground-floor desk. Carry a photo ID and earlier reports."},
 {"clinic":"Lotus Family Clinic","source":"Lotus Cancellation Policy","kw":"cancel cancellation policy reschedule","text":"Free cancellation up to 4 hours before the slot. Front desk: +91-11-5550-0101."},
 {"clinic":"CityCare Polyclinic","source":"CityCare Patient Instructions","kw":"report arrive document carry id check-in","text":"Check in at the Level 1 kiosk with your booking ID. Bring photo ID."},
 {"clinic":"Yamuna Skin & Dental","source":"Yamuna Clinic Handbook","kw":"report arrive document carry check-in cancel policy","text":"Arrive 10 minutes early with photo ID. Cancellations need 24 hours notice."},
]
