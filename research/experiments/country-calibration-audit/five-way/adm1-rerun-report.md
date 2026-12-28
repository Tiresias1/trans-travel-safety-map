# ADM1 dossier-quality rerun — 2026-11-30 rules

Run: sweep `dossier-quality-sweep-adm1-20261130` + cascade
`dossier-quality-cascade-adm1-20261130` + leak repair
`leak-repair-adm1-20261130` + rerate `dossier-quality-rerate-adm1-20261130`
(seed 20261127). Commits: see final line (data+report commit).

## Counts

- Swept: 3,241 ADM1 records — OK 687, THIN 1,976,
  POSTURE_EXCLUDED 577, STATS_MINUTIAE 1, GAP 0 (37 initial GAPs
  stripped from `results.jsonl` and rerun to definitive verdicts
  before the cascade; backup in
  `runs/dossier-quality-sweep-adm1-20261130/results.full.jsonl.bak`).
- Regenerated (cascade, ADM1 only, bottom-up alphabetical; general
  rules only — deviation signals, cross-division attribution, parent
  decontamination, dominant-division attribution, dead-source,
  severity fidelity, anti-history, statute prose; no hand-written
  text, no UK special-casing): 2,554 flagged → written 1,352;
  rejected by the blind leak/validation gate 1,163; gap_no_json 39.
  All text writes went to `data/admin1.json` (scores/bands/sources
  untouched at that stage).
- Leak repair (after cascade, before rerate): local rendered-gate
  scan found 2 ADM1 + 2 country failures; all 4 repaired by model
  re-blinding and re-verified clean (Bali blindSummary numeric
  score-bearing text; Wyoming 3 fields; CYM + MHL blindDiversity
  "islands"). See Diagnosis.
- Rerated: 1,352 focal units scheduled (parent + 2 nearest siblings,
  partners frozen; singleton-parent units fewer partners), 8,046
  calls planned. The $10 rerate cap stopped the run at 2,101 calls:
  ok 1,807, rejected 294, **transport_failure 0** (verified over all
  2,101 `result-iter*.json` files; nothing stripped or rerun).
  Fully rerated (all scheduled pairs attempted): 355 units — these
  are the only finals synced (`score = iterativeScore =
  rerate_final`, band re-derived, provenance recorded).
- Partial: 1 unit (Bolívar, 5/6 pairs) — keeps previous final.
- Uncovered by name (score intentionally left at previous final):
  996 scheduled units never reached before the cap, 1 partial,
  1,163 cascade-rejected + 39 gap_no_json (old dossier retained),
  687 OK units (dossier judged adequate — no rerate by design).
  Full name lists in the Appendix; machine records in
  `analysis/dossier_quality_rerate_adm1.json` (`per_unit`,
  `rerate_uncovered` in `research/dossier-quality-manifest-adm1.json`).
- Rerate protocol per call: seed = previous final; alpha 0.20
  through update 20, 0.08 through 25, 0.05 after
  (`GA.alpha_for_update`); no upper clamp. Priority order under the
  cap: previous final farthest from the parent final (equilibrium)
  first.

## Diagnosis (leak gate + two tool fixes)

- `dossier_quality_rerate.admin1_dossier` fell back to
  `neutralize(summary, name, iso3, "", [])` — parent name empty — for
  the 2,643 records without a `blindSummary`, so the parent name
  survived into every rendered dossier ("in Albania"-class leaks)
  and the preflight would have excluded nearly all of them. Fixed
  to the canonical `global_adm1_iterative` construction (parent
  name + sibling names + score values); mirrored in
  `leak_repair_adm1_20261130.admin1_dossier`.
- The renderer template's constant blocks (`PARENT NATIONAL
  FRAMEWORK` header; estimated-record `DATA STATUS ... national-
  level knowledge`) collide with the sibling token "national"
  (PNG "National Capital District", GRL "Northeast Greenland
  National Park") and false-flagged 34 ADM1 renders. The gate
  scans dossier content with those exact chrome strings removed
  (rerate preflight + leak lane); country dossiers are unaffected
  (the lines are absent there). Genuine failures (Bali score-bearing
  numerics; "islands") were repaired, not stripped.
- Cascade rejects are dominated by gate-overbroad hits on the
  *regenerated* text (substring "tur" in "future", sibling token
  "trans", validator invalids) — those units keep their previous
  dossier and are uncovered-by-name above.

## Cost

- Sweep: $1.2462
- Regeneration (cascade, 2,554 records): $3.8923
- Leak repair (4 units, 6 model calls): $0.0016
- Rerate (2,101 calls, cap-stopped): $10.0020
- **Total: $15.1421**

## Spot-checks

- Médéa (DZA): seed 0.0764 → rerate final 0.2073, 6/6 pairs ok —
  largest mover among synced units.
- Ahafo Region (GHA): 0.1356 → 0.2536, 6/6. Camagüey (CUB):
  0.5656 → 0.6809, 6/6.

## Build / tests / deploy

- `tools/build_data.py` → OK (233 countries, 3241 admin1 units;
  ranks, meta and `divisionSpread` re-derived from the new ADM1
  scores).
- `tools.test_freeze_paths`, `tools.test_instruments`,
  `tools.test_pipeline_invariants` → 40 tests OK.
- Cache tokens: `js/app.js` data files + `index.html` script
  `v=20261130c` → `v=20261130d`.
- Credential gate: `/tmp/.openrouter_key` present, mode 600, read
  by the provider adapter only; zero key matches in the staged
  diff (checked before commit).

## Residuals

- 294 rejected pairwise calls (parse failures) — no update applied.
- 996 scheduled units + 1 partial retain previous scores because
  the $10 cap was reached; a follow-up rerate (same priority
  order, append mode) is the way to cover them.
- 1,163 cascade-rejected + 39 gap_no_json units retain their
  previous dossiers; a second cascade pass after leak-repair is
  the follow-up for the re-blindable subset.
- `frozen/diversity/batch-*.json` CYM/MHL edits make
  `diversity_blind_sha256` pins in older frozen schedules stale;
  originals preserved in
  `analysis/leak_repair_adm1_backup_20261130.json` and git history.
- Aggregate of record: `analysis/dossier_quality_rerate_adm1.json`
  (`per_unit`); `pair-history.json` in the rerate run dir holds all
  2,101 iterations.


## Appendix — uncovered-by-name lists

### Rerate uncovered (cap/partial, previous final kept) (997)

- Bolívar (ECU)
- Al Bahah Region (SAU)
- South Kazakhstan Region (KAZ)
- Kinmen (TWN)
- Rumonge (BDI)
- Vĩnh Long (VNM)
- Gilgit-Baltistan (PAK)
- Ruyigi (BDI)
- Kerewan (GMB)
- Holguín (CUB)
- Osijek-Baranja (HRV)
- Azad Kashmir (PAK)
- Elbasan (ALB)
- Migori (KEN)
- Kanagawa (JPN)
- Jihočeský kraj (CZE)
- Vientiane (LAO)
- Colima (MEX)
- VALCEA (ROU)
- Kankan (GIN)
- Středočeský kraj (CZE)
- Qashqadaryo Region (UZB)
- Svay Rieng (KHM)
- Al Jabal al Akhdar (LBY)
- Mahdia (TUN)
- Vientiane Capital (LAO)
- Wien (AUT)
- Dubrovnik-Neretva (HRV)
- Dakhlet Nouadhibou (MRT)
- Va'a-o-Fonoti (WSM)
- Rocha (URY)
- Pomoravlje District (SRB)
- Saint Mark (GRD)
- Canton Capellen (LUX)
- Gasa (BTN)
- El Progreso (GTM)
- Monufia Governorate (EGY)
- Middle Shebelle (SOM)
- Provincia de Panamá Oeste (PAN)
- Abyei PCA (SDN)
- Đồng Nai (VNM)
- Bubanza (BDI)
- Tafilah (JOR)
- Branicevo District (SRB)
- Podunavlje District (SRB)
- Aïn Témouchent (DZA)
- Kwara (NGA)
- Wotho (MHL)
- Kwango (COD)
- Kirkuk (IRQ)
- Quinara (GNB)
- Al Khor and Al Thakhira (QAT)
- Khánh Hòa (VNM)
- Trinity Palmetto Point (KNA)
- Departamento de Morazán (SLV)
- Bay Islands (HND)
- Waikato Region (NZL)
- Kébili (TUN)
- CARAS-SEVERIN (ROU)
- Fa'asaleleage (WSM)
- Haut-Lomami (COD)
- Departamento de Santa Ana (SLV)
- Bejaia (DZA)
- East (CMR)
- Brunei-Muara (BRN)
- Gaga'emauga (WSM)
- Kisumu (KEN)
- Upper Nile (SSD)
- Hawke's Bay Region (NZL)
- Amazonas (VEN)
- Béqaa (LBN)
- Lindi (TZA)
- Tobago (TTO)
- Temburong (BRN)
- District of Gjakova (XKX)
- La Libertad (SLV)
- Bangui (CAF)
- Sangre Grande (TTO)
- Greater Accra Region (GHA)
- Oddar Meanchey (KHM)
- Nidwalden (CHE)
- Karbala (IRQ)
- Diyala (IRQ)
- Darkhan-Uul (MNG)
- Tocantins (BRA)
- Trashiyangtse (BTN)
- Lampung (IDN)
- Tutong (BRN)
- Al Wusta (OMN)
- Northern Ostrobothnia (FIN)
- Olancho (HND)
- Mutalau (NIU)
- Tacuarembó (URY)
- Baghdad (IRQ)
- Provincia de Chiriquí (PAN)
- Plav Municipality (MNE)
- Magdalena (COL)
- Aomori (JPN)
- Tombouctou (MLI)
- South Kordofan (SDN)
- Mary (TKM)
- Cauca (COL)
- Pwani (TZA)
- Bolama (GNB)
- Attapeu (LAO)
- Saint Andrew (BRB)
- Canton Luxembourg (LUX)
- Pardubický kraj (CZE)
- Gjirokastër (ALB)
- Andrijevica Municipality (MNE)
- Tunapuna-Piarco (TTO)
- Borsod-Abaúj-Zemplén (HUN)
- Toi (NIU)
- Shinyanga (TZA)
- Hovsgel (MNG)
- Kagoshima Prefecture (JPN)
- Ta'izz Governorate (YEM)
- Monte Plata (DOM)
- Ismailia Governorate (EGY)
- Eastern (ZMB)
- Galicia (ESP)
- Aruba (ABW)
- Guayas (ECU)
- El Paraíso (HND)
- Port of Spain (TTO)
- Ailuk (MHL)
- Western Area (SLE)
- Bà Rịa–Vũng Tàu (VNM)
- Vlorë (ALB)
- Schleswig-Holstein (DEU)
- Az Zawiyah (LBY)
- Jonglei (SSD)
- Zavkhan (MNG)
- Pursat (KHM)
- Laamu (MDV)
- Nógrád (HUN)
- Region of Žilina (SVK)
- Departamento de Cuscatlán (SLV)
- Canton Redange (LUX)
- Province 1 (NPL)
- Region of Košice (SVK)
- Nukufetau (TUV)
- Izabal (GTM)
- Chuuk (FSM)
- Kon Tum (VNM)
- Cần Thơ (VNM)
- Aakkâr (LBN)
- Dasoguz (TKM)
- Jizzakh Region (UZB)
- Amur Oblast (RUS)
- Region of Trenčín (SVK)
- Mykolaiv Oblast (UKR)
- An Giang (VNM)
- Soroca (MDA)
- Amazonas (COL)
- Choluteca (HND)
- An-Najaf (IRQ)
- Departamento de Usulután (SLV)
- Yamaguchi (JPN)
- Fez-Meknes (MAR)
- Adıyaman (TUR)
- Canton Vianden (LUX)
- Segou (MLI)
- Haifa (ISR)
- Turkana (KEN)
- Khovd (MNG)
- Trà Vinh (VNM)
- Lebap (TKM)
- Kweneng District (BWA)
- Hsinchu County (TWN)
- Mangystau Region (KAZ)
- Canton Diekirch (LUX)
- Kep (KHM)
- Quneitra (SYR)
- Penghu (TWN)
- Miaoli County (TWN)
- Hlavní město Praha (CZE)
- Noonu (MDV)
- Kraj Vysočina (CZE)
- San Juan-Laventille (TTO)
- Adjara (GEO)
- Vzhodna (SVN)
- Nicosia (CYP)
- Rīga (LVA)
- Pernik (BGR)
- Malampa (VUT)
- Zaire (AGO)
- Plužine Municipality (MNE)
- Đồng Tháp (VNM)
- Ghanzi District (BWA)
- San Martín (PER)
- Dhi Qar (IRQ)
- West Kazakhstan Region (KAZ)
- Tehran (IRN)
- Tipaza (DZA)
- Andijan Region (UZB)
- Namangan Region (UZB)
- Kgatleng District (BWA)
- Sarpang (BTN)
- Syrmia District (SRB)
- FARO (PRT)
- Loja (ECU)
- Jiangsu Province (CHN)
- Southern Governorate (BHR)
- Rezina (MDA)
- Ujae (MHL)
- CENTRAL REGION (SGP)
- Shan (MMR)
- Plateaux Region (TGO)
- Departamento de San Miguel (SLV)
- Jerash (JOR)
- Tiranë (ALB)
- Utena County (LTU)
- Luapula (ZMB)
- Nordland (NOR)
- Koprivnica-Križevci (HRV)
- Bahia (BRA)
- Wangdue Phodrang (BTN)
- Gharbiyya Governorate (EGY)
- Thessalia-Central Greece (GRC)
- Augšdaugavas novads (LVA)
- CAAZAPA (PRY)
- Saint Peter Basseterre (KNA)
- Murzuq (LBY)
- Damietta Governorate (EGY)
- Ancash (PER)
- Junín (PER)
- Benue (NGA)
- Mohale's Hoek District (LSO)
- Canton Wiltz (LUX)
- Samdrup Jongkhar (BTN)
- Canton Clervaux (LUX)
- Nukulaelae (TUV)
- North Central Province (LKA)
- Zaporizhia Oblast (UKR)
- Ocotepeque (HND)
- Al Mahrah Governorate (YEM)
- Sud-Ouest (BFA)
- Cantemir (MDA)
- Falesti (MDA)
- Huehuetenango (GTM)
- Xorazm Region (UZB)
- Tiền Giang (VNM)
- Saint George (DMA)
- Ninh Thuận (VNM)
- Departamento de Cabañas (SLV)
- Klaipeda County (LTU)
- Qacha's Nek District (LSO)
- Paul (CPV)
- Terengganu (MYS)
- Nghệ An (VNM)
- Tottori Prefecture (JPN)
- Masvingo (ZWE)
- Lusaka (ZMB)
- Saramacca (SUR)
- Mondulkiri (KHM)
- Gabès (TUN)
- Cacheu (GNB)
- Mudug (SOM)
- Drochia (MDA)
- Nordrhein-Westfalen (DEU)
- Chin (MMR)
- Jura (CHE)
- Penang (MYS)
- Malanje (AGO)
- Hamadan (IRN)
- La Romana (DOM)
- Mai-Ndombe (COD)
- GUAIRA (PRY)
- Atsimo-Andrefana (MDG)
- Western (ZMB)
- Saint Patrick (GRD)
- Taoyuan (TWN)
- Houaphan (LAO)
- North-Western (ZMB)
- Isle of Youth (CUB)
- Kigoma (TZA)
- Lapland (FIN)
- Al-Sulaimaniyah (IRQ)
- District of Ferizaj (XKX)
- Al Jawf Governorate (YEM)
- Armavir (ARM)
- Saldus novads (LVA)
- Savanes (CIV)
- Bến Tre (VNM)
- Sal (CPV)
- Gegharkunik (ARM)
- Malaita (SLB)
- Dornogovi (MNG)
- Lofa (LBR)
- Rivercess (LBR)
- West Sumatra (IDN)
- Sassandra-Marahoue (CIV)
- Matsiatra Ambony (MDG)
- Gżira (MLT)
- Nord-Ubangi (COD)
- Adamaoua (CMR)
- Oudomxay (LAO)
- Saint Elizabeth (JAM)
- Departamento de Sonsonate (SLV)
- Las Tunas (CUB)
- RegiÃ³n de Atacama (CHL)
- Gros Islet (LCA)
- Msida (MLT)
- Siem Reap (KHM)
- Cataluña/Catalunya (ESP)
- Corozal (BLZ)
- Sverdlovsk Oblast (RUS)
- Erongo (NAM)
- TULCEA (ROU)
- Vaitupu (TUV)
- Maseru District (LSO)
- Boke (GIN)
- Zuid-Holland (NLD)
- Yilan County (TWN)
- Dhofar (OMN)
- Southern District (BWA)
- Fukui Prefecture (JPN)
- Tataouine (TUN)
- Barina-Waini (GUY)
- Point Fortin (TTO)
- Cajamarca (PER)
- Lakes (SSD)
- Tadjourah (DJI)
- NEAMT (ROU)
- Western Region (UGA)
- Ghat (LBY)
- Yazd (IRN)
- Plzeňský kraj (CZE)
- Ryanggang (PRK)
- Hakupu (NIU)
- Granma (CUB)
- Yaren (NRU)
- Makefu (NIU)
- Rēzeknes novads (LVA)
- Jelgavas (LVA)
- Cuando Cubango (AGO)
- Arkhangai (MNG)
- Al-Qadisiyah (IRQ)
- Sindh (PAK)
- Kurdistan (IRN)
- Al-Anbar (IRQ)
- Centrale Region (TGO)
- Eastern Region (UGA)
- Burgas (BGR)
- Attica (GRC)
- Kitui (KEN)
- Liberecký kraj (CZE)
- Provincia de Panamá (PAN)
- Uusimaa (FIN)
- Vakinankaratra (MDG)
- Kardzhali (BGR)
- Barbuda (ATG)
- Epirus-Western Macedonia (GRC)
- Maradi (NER)
- Margibi (LBR)
- Maryland (LBR)
- Cook Islands (COK)
- Babil (IRQ)
- Central Kalimantan (IDN)
- Pedernales (DOM)
- Rheinland-Pfalz (DEU)
- Chukha (BTN)
- Punakha (BTN)
- Egean (GRC)
- Northern (SDN)
- Khatlon Region (TJK)
- Wakayama Prefecture (JPN)
- Moore's Island (BHS)
- Vestfold og Telemark (NOR)
- 'Asir Region (SAU)
- Litoral Province (GNQ)
- Gibraltar (GIB)
- Zacapa (GTM)
- Ningxia Ningxia Hui Autonomous Region (CHN)
- Talsu novads (LVA)
- Saint Andrew (GRD)
- Principado de Asturias (ESP)
- Al Marj (LBY)
- Provincia de Los Santos (PAN)
- Aswan Governorate (EGY)
- Stefan Voda (MDA)
- Sliven (BGR)
- Banadir (SOM)
- Annaba (DZA)
- Zanzan (CIV)
- Vilnius County (LTU)
- Chisinau (MDA)
- Kachin (MMR)
- Tunis (TUN)
- Pest (HUN)
- Departamento de San Salvador (SLV)
- North Kazakhstan Region (KAZ)
- Jambyl Region (KAZ)
- South Ostrobothnia (FIN)
- Uruzgan (AFG)
- SUCEAVA (ROU)
- Kunene (NAM)
- Saint George (BRB)
- Trelawny (JAM)
- Yap (FSM)
- Kelantan (MYS)
- Agaléga (MUS)
- North-East District (BWA)
- Jūrmalas (LVA)
- Malatya (TUR)
- Dhaalu (MDV)
- SETÃBAL (PRT)
- CAAGUAZU (PRY)
- Navoiy Region (UZB)
- Canton Esch-sur-Alzette (LUX)
- Sava (MDG)
- Macedonia-Thrace (GRC)
- Győr-Moson-Sopron (HUN)
- Lae (MHL)
- Mtskheta-Mtianeti (GEO)
- Mogilev (BLR)
- Wele-Nzas Province (GNQ)
- Western Province (LKA)
- Töv (MNG)
- Fergana Region (UZB)
- Golestan (IRN)
- Tongatapu (TON)
- CONSTANTA (ROU)
- Hậu Giang (VNM)
- MEHEDINTI (ROU)
- Saga Prefecture (JPN)
- Saint Paul's Bay (MLT)
- Kostanay Region (KAZ)
- Schaffhausen (CHE)
- Västerbottens län (SWE)
- Rakhine (MMR)
- Nisporeni (MDA)
- Jakarta Special Capital Region (IDN)
- Islamabad Capital Territory (PAK)
- Paysandú (URY)
- Mexico (MEX)
- Astana (KAZ)
- Tây Ninh (VNM)
- Grand Cay (BHS)
- Valle Du Bandama (CIV)
- 'Amran Governorate (YEM)
- ASUNCION (PRY)
- Razgrad (BGR)
- Lào Cai (VNM)
- Grand Cape Mount (LBR)
- Mashonaland West (ZWE)
- Salavan (LAO)
- Mayabeque (CUB)
- Taitung County (TWN)
- Western Bahr el Ghazal (SSD)
- Mtwara (TZA)
- Tabora (TZA)
- Kyiv Oblast (UKR)
- Ocnita (MDA)
- Arusha (TZA)
- Kayah (MMR)
- Tukuma novads (LVA)
- Bình Phước (VNM)
- Bulawayo (ZWE)
- North Pyongan (PRK)
- Sistan and Baluchestan (IRN)
- Tamakautoga (NIU)
- País Vasco/Euskadi (ESP)
- Bali (IDN)
- Tekirdağ (TUR)
- Al Mahwit Governorate (YEM)
- South Sumatra (IDN)
- Addu (MDV)
- Điện Biên (VNM)
- Bengkulu (IDN)
- Montserrado (LBR)
- Mymensingh (BGD)
- Clarendon (JAM)
- Gabu (GNB)
- Region of Trnava (SVK)
- Attard (MLT)
- Viljandi maakond (EST)
- Doha (QAT)
- Baja California (MEX)
- Zhejiang Province (CHN)
- Nord (BFA)
- District of Peja (XKX)
- Ewa (NRU)
- Cuanza Norte (AGO)
- Almaty Region (KAZ)
- Castries (LCA)
- River Gee (LBR)
- Gunma (JPN)
- Benguela (AGO)
- Oita (JPN)
- Minsk City (BLR)
- Madhya Pradesh (IND)
- Ninawa (IRQ)
- Jalapa (GTM)
- Grenadines (VCT)
- Kiên Giang (VNM)
- PORTO (PRT)
- Surxondaryo Region (UZB)
- Raymah Governorate (YEM)
- Béni Mellal-Khénifra (MAR)
- Suchitepéquez (GTM)
- Monaco (MCO)
- Pyongyang (PRK)
- Kayangel (PLW)
- Tajura' wa an Nawahi al Arba (LBY)
- Grand Gedeh (LBR)
- Saint Thomas (JAM)
- RegiÃ³n de Coquimbo (CHL)
- Gaafu Dhaalu (MDV)
- Rivne Oblast (UKR)
- Durango (MEX)
- SIngerei (MDA)
- Anosy (MDG)
- Atyrau Region (KAZ)
- Västernorrlands län (SWE)
- Pietà (MLT)
- Caraga (PHL)
- District of Prishtina (XKX)
- Sabaragamuwa Province (LKA)
- Siauliai County (LTU)
- Boucle du Mouhoun (BFA)
- Choiseul (SLB)
- Vas (HUN)
- Nanumea (TUV)
- Aragatsotn (ARM)
- Orhei (MDA)
- Chobe District (BWA)
- Atlántida (HND)
- Plateau Central (BFA)
- Jilin Province (CHN)
- Požega-Slavonia (HRV)
- Midtjylland (DNK)
- Osmaniye (TUR)
- Durrës (ALB)
- Berat (ALB)
- Samarqand Region (UZB)
- Enugu (NGA)
- Orkhon (MNG)
- Ajloun (JOR)
- Odessa Oblast (UKR)
- Vratsa (BGR)
- Nam Định (VNM)
- Appenzell Innerrhoden (CHE)
- Oberösterreich (AUT)
- Liepājas (LVA)
- Gifu Prefecture (JPN)
- Appenzell Ausserrhoden (CHE)
- Pingtung County (TWN)
- Montevideo (URY)
- Flacq (MUS)
- Limbažu novads (LVA)
- Bắc Kạn (VNM)
- Quintana Roo (MEX)
- Lija (MLT)
- Qazvin (IRN)
- Monseñor Nouel (DOM)
- Sfax (TUN)
- Gulbenes novads (LVA)
- North Hwanghae (PRK)
- North Carribean Coast Autonomous Region (NIC)
- Moscow (RUS)
- Grand Bassa (LBR)
- Xaignabouli (LAO)
- Quảng Ngãi (VNM)
- Matabeleland South (ZWE)
- Denigomodu (NRU)
- Kabul (AFG)
- Bình Thuận (VNM)
- Matabeleland North (ZWE)
- Ucayali (PER)
- Balvu novads (LVA)
- Gia Lai (VNM)
- Taichung (TWN)
- Pazardzhik (BGR)
- Artemisa (CUB)
- Ialoveni (MDA)
- Tabuk Region (SAU)
- Nara Prefecture (JPN)
- Somogy (HUN)
- Trabzon (TUR)
- Malé (MDV)
- Outer Isla (SYC)
- Bremen (DEU)
- RIscani (MDA)
- Sao Paulo (BRA)
- Khammouane (LAO)
- Ternopil Oblast (UKR)
- Analamanga (MDG)
- Conakry (GIN)
- Cao Bằng (VNM)
- Capital Governorate (BHR)
- Kié-Ntem Province (GNQ)
- Uppsala län (SWE)
- Fukushima (JPN)
- Tanitharyi (MMR)
- Moscow Oblast (RUS)
- Atsinanana (MDG)
- Arequipa (PER)
- Zanjan (IRN)
- New Providence (BHS)
- Almaty (KAZ)
- Jihomoravský kraj (CZE)
- Varna (BGR)
- Tbilisi (GEO)
- Kyiv (UKR)
- Awdal (SOM)
- Ogooué-Maritime (GAB)
- Samara Oblast (RUS)
- Saigang (MMR)
- Jhārkhand (IND)
- Manchester (JAM)
- Penza Oblast (RUS)
- West Sulawesi (IDN)
- Blekinge län (SWE)
- São Tomé Province (STP)
- Gotlands län (SWE)
- North Carolina (USA)
- Lika-Senj (HRV)
- Qormi (MLT)
- Bas-Sassandra (CIV)
- Iringa (TZA)
- ÑEEMBUCU (PRY)
- Sancti Spiritus (CUB)
- South Abaco (BHS)
- Kyoto Prefecture (JPN)
- Port Louis (MUS)
- BOTOSANI (ROU)
- Karaganda Region (KAZ)
- Uvs (MNG)
- Marrakech-Safi (MAR)
- Brokopondo (SUR)
- Jelgavas novads (LVA)
- Tianjin Municipality (CHN)
- Inner Mongolia Autonomous Region (CHN)
- Saint George (VCT)
- Miyazaki Prefecture (JPN)
- Hà Nội	 (VNM)
- Rabat-Salé-Kenitra (MAR)
- Nevşehir (TUR)
- Naxxar (MLT)
- Targovishte (BGR)
- Kuldīgas novads (LVA)
- Ħamrun (MLT)
- Médenine (TUN)
- Paro (BTN)
- Central District (BWA)
- Comarca Ngäbe-Buglé (PAN)
- Hainan Province (CHN)
- Kronobergs län (SWE)
- Kumamoto (JPN)
- Ivano-Frankivsk Oblast (UKR)
- Makira (SLB)
- Gaza (MOZ)
- Hadhramaut (YEM)
- WEST REGION (SGP)
- North Kalimantan (IDN)
- Iwate (JPN)
- Kamchatka Krai (RUS)
- Mārupes novads (LVA)
- Tombali (GNB)
- North-West District (BWA)
- Ngounié (GAB)
- Sabah (MYS)
- An Nuqat al Khams (LBY)
- Gomel (BLR)
- Đắk Nông (VNM)
- Saint Luke (DMA)
- Kasserine (TUN)
- Giza Governorate (EGY)
- CORDILLERA (PRY)
- Kirkop (MLT)
- Nagano (JPN)
- Graubünden (CHE)
- Līvānu novads (LVA)
- Vatovavy-Fitovinany (MDG)
- Markazi (IRN)
- Busan (KOR)
- Tolna (HUN)
- Bengo (AGO)
- Western Province (RWA)
- BUZAU (ROU)
- Rum Cay (BHS)
- Aqaba (JOR)
- East Berbice-Corentyne (GUY)
- Hunan Province (CHN)
- Heilongjiang Province (CHN)
- Port Glaud (SYC)
- Vava'u (TON)
- Uttarākhand (IND)
- Central (FJI)
- Qala (MLT)
- Maldonado (URY)
- Littoral (BEN)
- Uthai Thani Province (THA)
- North Gyeongsang (KOR)
- Belize (BLZ)
- South Khorasan (IRN)
- RegiÃ³n del Libertador Bernardo O'Higgins (CHL)
- West Bank (PSE)
- Tashkent (UZB)
- Jiangxi Province (CHN)
- Avatele (NIU)
- North Sumatra (IDN)
- BRAGANÃA (PRT)
- Saint David (DMA)
- Erbil (IRQ)
- Cairo Governorate (EGY)
- Karlovarský kraj (CZE)
- Fejér (HUN)
- Dingli (MLT)
- San Vicente (SLV)
- Laikipia (KEN)
- Sohag Governorate (EGY)
- Zinder/Diffa (NER)
- Kharkiv Oblast (UKR)
- Munster (IRL)
- Amoron'i Mania (MDG)
- Kapisa (AFG)
- Phnom Penh (KHM)
- Central Java (IDN)
- Kohgiluyeh and Boyer-Ahmad (IRN)
- Fryslân (NLD)
- Eastern Province (RWA)
- RegiÃ³n de AysÃ©n del Gral.IbaÃ±ez del Campo (CHL)
- Quảng Bình (VNM)
- Ragged Island (BHS)
- Dodoma (TZA)
- Rio Granda do Norte (BRA)
- Khuzestan (IRN)
- Puebla (MEX)
- Siliana (TUN)
- Yoro (HND)
- Saint Peter (ATG)
- Yamanashi (JPN)
- Nibok (NRU)
- Asyut Governorate (EGY)
- Siguldas novads (LVA)
- Kochi Prefecture (JPN)
- Kermanshah (IRN)
- Phú Yên (VNM)
- Isabel (SLB)
- CENTRAL (PRY)
- Cross River (NGA)
- District Autonome De Yamoussoukro (CIV)
- Okayama Prefecture (JPN)
- Jewish Autonomous Oblast (RUS)
- Negeri Sembilan (MYS)
- Tirol (AUT)
- Morogoro (TZA)
- Toyama (JPN)
- Żabbar (MLT)
- Sarawak (MYS)
- Plateaux (COG)
- Dili (TLS)
- Kaunas County (LTU)
- Akmola Region (KAZ)
- Isfahan (IRN)
- Ma'an (JOR)
- Sofia City (BGR)
- Vitebsk (BLR)
- Magway (MMR)
- Città di San Marino (SMR)
- Choiseul (LCA)
- North Khorasan (IRN)
- Jēkabpils novads (LVA)
- Udmurtia (RUS)
- Otago Region (NZL)
- Cuyuni-Mazaruni (GUY)
- Districts of Republican Subordination (TJK)
- Daykundi (AFG)
- Ad Dali' Governorate (YEM)
- Obwalden (CHE)
- Chelyabinsk Oblast (RUS)
- Poltava Oblast (UKR)
- Nyeri (KEN)
- ÃVORA (PRT)
- Centre-Ouest (BFA)
- Zahodna Slovenija (SVN)
- Northern Region (MWI)
- Skåne län (SWE)
- Sankuru (COD)
- Mahaica-Berbice (GUY)
- Leribe District (LSO)
- Pskov Oblast (RUS)
- Central Region (GHA)
- Bar Municipality (MNE)
- Sofia (BGR)
- Santa Bárbara (HND)
- Connacht (IRL)
- Cienfuegos (CUB)
- Đắk Lắk (VNM)
- Saint George (GRD)
- Hallands län (SWE)
- Yangon (MMR)
- Centre-Sud (BFA)
- Akita (JPN)
- LEIRIA (PRT)
- Kogi (NGA)
- Żebbuġ Malta (MLT)
- Zaghouan (TUN)
- Yerevan (ARM)
- Riau Islands (IDN)
- Baja Verapaz (GTM)
- Genève (CHE)
- Gabrovo (BGR)
- Burgenland (AUT)
- Jowzjan (AFG)
- Lacs (CIV)
- Southern Region (MWI)
- Black Point (BHS)
- Kerman (IRN)
- Badakhshan (AFG)
- Ruvuma (TZA)
- Samangan (AFG)
- Namukulu (NIU)
- Mġarr (MLT)
- Crete (GRC)
- Zürich (CHE)
- Östergötlands län (SWE)
- Veliko Tarnovo (BGR)
- Airai (PLW)
- Telsiai County (LTU)
- Cetinje Municipality (MNE)
- Guaviare (COL)
- Vidin (BGR)
- Tuyên Quang (VNM)
- GALATI (ROU)
- Dhaka (BGD)
- Potaro-Siparuni (GUY)
- Hauts-Bassins (BFA)
- Quiché (GTM)
- Bormla (MLT)
- Paola (MLT)
- South-East District (BWA)
- Long An (VNM)
- Mari El (RUS)
- Ishikawa Prefecture (JPN)
- Grand Anse (SYC)
- VISEU (PRT)
- Casablanca-Settat (MAR)
- Khmelnytskyi Oblast (UKR)
- Örebro län (SWE)
- Mashonaland East (ZWE)
- Smolyan (BGR)
- Seoul (KOR)
- Marsabit (KEN)
- Calabarzon (PHL)
- Flevoland (NLD)
- RegiÃ³n de Los RÃ­os (CHL)
- Charlotte (VCT)
- Altai Krai (RUS)
- Borgo Maggiore (SMR)
- Balkh (AFG)
- Krasnodar Krai (RUS)
- Huambo (AGO)
- CASTELO BRANCO (PRT)
- La RiviÃ¨re (SYC)
- Wyoming (USA)
- Cantabria (ESP)
- Nabeul (TUN)
- Saint Loui (SYC)
- Matanzas (CUB)
- Umm Slal (QAT)
- Glacis (SYC)
- Lạng Sơn (VNM)
- Bauskas novads (LVA)
- Vinnytsia Oblast (UKR)
- Aragón (ESP)
- Lviv Oblast (UKR)
- Fars (IRN)
- Gafsa (TUN)
- Saint Andrew (DMA)
- Jendouba (TUN)
- Rio de Jeneiro (BRA)
- Davao Region (PHL)
- Södermanlands län (SWE)
- Ulaanbaatar (MNG)
- Saint Barthélemy (BLM)
- Bạc Liêu (VNM)
- Phú Thọ (VNM)
- Saint John (DMA)
- Ninh Bình (VNM)
- Bago (MMR)
- East Grand Bahama (BHS)
- Chaharmahal and Bakhtiari (IRN)
- District of Prizren (XKX)
- Sousse (TUN)
- Tashkent Region (UZB)
- Viken (NOR)
- Mqabba (MLT)
- Redonda (ATG)
- Kilimanjaro (TZA)
- Maputo (MOZ)
- Semnan (IRN)
- Thaa (MDV)
- Christ Church (BRB)
- Paramaribo (SUR)
- Kakheti (GEO)
- BOQUERON (PRY)
- East Java (IDN)
- Acquaviva (SMR)
- Homa Bay (KEN)
- Ghadamis (LBY)
- Haa Alif (MDV)
- Mojkovac Municipality (MNE)
- Dobeles novads (LVA)
- Auckland Region (NZL)
- Edirne (TUR)
- Bern (CHE)
- Villa Clara (CUB)
- Haut-Katanga (COD)
- Kalmar län (SWE)
- Western (FJI)
- CONCEPCION (PRY)
- Murmansk Oblast (RUS)
- Saint George (ATG)
- Chinandega (NIC)
- Irbid (JOR)
- Perm Krai (RUS)
- Parwan (AFG)
- Exuma (BHS)
- Copperbelt (ZMB)
- Northern Ireland (GBR)
- Sud-Ubangi (COD)
- Biminis (BHS)
- GORJ (ROU)
- Tokushima Prefecture (JPN)
- Hormozgan (IRN)
- Muscat (OMN)
- Thanh Hóa (VNM)
- Sơn La (VNM)
- Kinshasa (COD)
- Smiltenes novads (LVA)
- GUARDA (PRT)
- RegiÃ£o AutÃ³noma dos AÃ§ores (PRT)
- Phoenix Islands (KIR)
- 'Eua (TON)
- Keelung (TWN)
- Takamaka (SYC)
- Sirdaryo Region (UZB)
- Ayeyarwady (MMR)
- Al Marqab (LBY)
- Anse Etoil (SYC)
- Tozeur (TUN)
- North Pemba (TZA)
- Bioko Norte (GNQ)
- Red Sea (SDN)
- Anse Aux P (SYC)
- Socotra (YEM)
- Hưng Yên (VNM)
- Sivas (TUR)
- Thừa Thiên Huế (VNM)
- Kuala Lumpur (MYS)
- Fiorentino (SMR)
- Valkas novads (LVA)
- Chiesanuova (SMR)
- Orellana (ECU)
- Cat Island (BHS)
- DAMBOVITA (ROU)
- West Kalimantan (IDN)
- Mon (MMR)
- Guadeloupe (GLP)
- Mashonaland Central (ZWE)
- East Nusa Tenggara (IDN)
- Anhui Province (CHN)
- Meemu (MDV)
- Gyeonggi (KOR)
- Madonas novads (LVA)
- Vologda Oblast (RUS)
- Arkhangelsk Oblast (RUS)
- Putrajaya (MYS)
- Havana (CUB)
- Northern Province (RWA)
- Kampot (KHM)
- Lattakia (SYR)
- Dennery (LCA)
- Thimpu (BTN)
- Żebbuġ Gozo (MLT)
- Chuy Region (KGZ)
- Ghajnsielem (MLT)
- Shaanxi Province (CHN)
- Ihorombe (MDG)
- Ogres novads (LVA)
- Hakkâri (TUR)
- Hualien County (TWN)
- Central Region (MWI)
- Saint Paul (ATG)
- Central Luzon (PHL)
- Mandalay (MMR)
- Nyanga (GAB)
- ALTO PARAGUAY (PRY)
- VILA REAL (PRT)
- Chaguanas (TTO)
- Keserwan-Jbeil (LBN)
- Provincia de Herrera (PAN)
- Itasy (MDG)
### Cascade non-written (previous dossier kept) (1202)

- Idaho (USA)
- Korçë (ALB)
- Dibër (ALB)
- Kukës (ALB)
- Shkodër (ALB)
- Lezhë (ALB)
- Saarland (DEU)
- La Paz (HND)
- Colón (HND)
- Lempira (HND)
- Intibucá (HND)
- Comayagua (HND)
- Copán (HND)
- Valle (HND)
- Wadi al Hayaa (LBY)
- Al Butnan (LBY)
- Ajdabiya (LBY)
- Surt (LBY)
- Al Qubbah (LBY)
- Sabha (LBY)
- Al Kufrah (LBY)
- Al Jufrah (LBY)
- Zou (BEN)
- Alibori (BEN)
- Saint Mary (JAM)
- Hanover (JAM)
- Saint Andrew (JAM)
- Kingston (JAM)
- Gash-Barka Region (ERI)
- Southern Red Sea Region (ERI)
- Ghanzi (AFG)
- Nimruz (AFG)
- Bamyan (AFG)
- Panjshir (AFG)
- Nuristan (AFG)
- Logar (AFG)
- Paktika (AFG)
- Ha'apai (TON)
- Racha-Lechkhumi and Kvemo Svaneti (GEO)
- Kvemo Kartli (GEO)
- Samegrelo-Zemo Svaneti (GEO)
- Shida Kartli (GEO)
- Guria (GEO)
- Bizerte (TUN)
- Manouba (TUN)
- El Kef (TUN)
- Monastir (TUN)
- Ariana (TUN)
- Béja (TUN)
- Ben Arous (TUN)
- Sidi Bouzid (TUN)
- Archipiélago de San Andrés, Providencia y Santa Catalina (COL)
- Cundinamarca (COL)
- Arauca (COL)
- Bogota Capital District (COL)
- La Guajira (COL)
- Sucre (COL)
- Dornod (MNG)
- Govi-Altai (MNG)
- Bulgan (MNG)
- Ömnögovi (MNG)
- Khentii (MNG)
- England (GBR)
- Autonomous Republic of Crimea (UKR)
- Chernivtsi Oblast (UKR)
- Dnipropetrovsk Oblast (UKR)
- Chernihiv Oblast (UKR)
- Kirovohrad Oblast (UKR)
- Kherson Oblast (UKR)
- Zhytomyr Oblast (UKR)
- Zakarpattia Oblast (UKR)
- Cherkasy Oblast (UKR)
- Parana (BRA)
- Piaui (BRA)
- Mato Grosso do Sul (BRA)
- Rio Grande do Sul (BRA)
- Santa Catarina (BRA)
- Malacca (MYS)
- Bong (LBR)
- Gbarpolu (LBR)
- Bomi (LBR)
- Nimba (LBR)
- East Kazakhstan Region (KAZ)
- Pavlodar Region (KAZ)
- Temotu (SLB)
- Guadalcanal (SLB)
- Central (SLB)
- Capital Territory (Honiara) (SLB)
- Rennell and Bellona (SLB)
- Western (SLB)
- Kuyavian-Pomeranian Voivodeship (POL)
- Opole Voivodeship (POL)
- Greater Poland Voivodeship (POL)
- Masovian Voivodeship (POL)
- Lubusz Voivodeship (POL)
- Lower Silesian Voivodeship (POL)
- Northern Region (UGA)
- Mazandaran (IRN)
- Lorestan (IRN)
- Qom (IRN)
- West Azerbaijan (IRN)
- Mazandaran (IRN)
- Bushehr (IRN)
- Gilan (IRN)
- Ardabil (IRN)
- Razavi Khorasan (IRN)
- Niutao (TUV)
- Uttar Pradesh (IND)
- Mahārāshtra (IND)
- Andaman and Nicobar Islands (IND)
- Delhi (IND)
- Ladākh (IND)
- Telangāna (IND)
- Bihār (IND)
- Jammu and Kashmīr (IND)
- Kerala (IND)
- Goa (IND)
- Haryāna (IND)
- Chhattīsgarh (IND)
- Chandīgarh (IND)
- Assam (IND)
- Gujarāt (IND)
- Odisha (IND)
- Andhra Pradesh (IND)
- Saint Philip (BRB)
- Saint John (BRB)
- Saint James (BRB)
- Saint Michael (BRB)
- Saint Thomas (BRB)
- Saint Peter (BRB)
- Saint Joseph (BRB)
- Saint Lucy (BRB)
- Ma'rib Governorate (YEM)
- Al Hudaydah Governorate (YEM)
- Hajjah Governorate (YEM)
- Abyan Governorate (YEM)
- Ica (PER)
- Huancavelica (PER)
- Loreto (PER)
- Municipalidad Metropolitana de Lima (PER)
- Moquegua (PER)
- Tacna (PER)
- Lambayeque (PER)
- Apurímac (PER)
- Piura (PER)
- Lima (PER)
- El Callao (PER)
- Tel Aviv (ISR)
- Northern District (ISR)
- Jujuy (ARG)
- Córdoba (ARG)
- Mendoza (ARG)
- Santa Fe (ARG)
- Buenos Aires (ARG)
- Corse (FRA)
- Île-de-France (FRA)
- Bourgogne-Franche-Comté (FRA)
- Hauts-de-France (FRA)
- Occitanie (FRA)
- Normandie (FRA)
- Provence-Alpes-Côte d'Azur (FRA)
- Pays de la Loire (FRA)
- Southwest (MKD)
- Tartu maakond (EST)
- Harju maakond (EST)
- Valga maakond (EST)
- Pärnu maakond (EST)
- Saare maakond (EST)
- Lääne maakond (EST)
- Ida-Viru maakond (EST)
- Hiiu maakond (EST)
- Järva maakond (EST)
- Rapla maakond (EST)
- Võru maakond (EST)
- Jõgeva maakond (EST)
- Lääne-Viru maakond (EST)
- Põlva maakond (EST)
- Princes Town (TTO)
- San Fernando (TTO)
- Couva-Tabaquite-Talparo (TTO)
- Diego Martin (TTO)
- Penal-Debe (TTO)
- Rio Claro-Mayaro (TTO)
- Békés (HUN)
- Bács-Kiskun (HUN)
- Csongrád-Csanád (HUN)
- Szabolcs-Szatmár-Bereg (HUN)
- Hajdú-Bihar (HUN)
- Komárom-Esztergom (HUN)
- Zala (HUN)
- Heves (HUN)
- Veszprém (HUN)
- Baranya (HUN)
- Jász-Nagykun-Szolnok (HUN)
- Moheli (COM)
- Anjouan (COM)
- Grande Comore (COM)
- Blagoevgrad (BGR)
- Pleven (BGR)
- Kyustendil (BGR)
- Shumen (BGR)
- Plovdiv (BGR)
- Stara Zagora (BGR)
- Silistra (BGR)
- Ruse (BGR)
- Haskovo (BGR)
- Yambol (BGR)
- Dobrich (BGR)
- Andorra la Vella (AND)
- Escaldes-Engordany (AND)
- Tandjilé (TCD)
- Chari-Baguirmi (TCD)
- Kanem (TCD)
- Bahr el Gazel (TCD)
- Wadi Fira (TCD)
- Mandoul (TCD)
- Moyen-Chari (TCD)
- VIANA DO CASTELO (PRT)
- BRAGA (PRT)
- AVEIRO (PRT)
- BEJA (PRT)
- COIMBRA (PRT)
- RegiÃ£o AutÃ³noma da Madeira (PRT)
- Makkah Region (SAU)
- Hayel Region (SAU)
- Dubasari (MDA)
- Floresti (MDA)
- Cahul (MDA)
- Cimislia (MDA)
- Soldanesti (MDA)
- Balti (MDA)
- Telenesti (MDA)
- Bender (MDA)
- Obock (DJI)
- Region of Bratislava (SVK)
- Region of Nitra (SVK)
- Kırıkkale (TUR)
- Eskişehir (TUR)
- Ordu (TUR)
- İstanbul (TUR)
- Tokat (TUR)
- Erzincan (TUR)
- Afyonkarahisar (TUR)
- Mardin (TUR)
- Sakarya (TUR)
- Samsun (TUR)
- Mersin (TUR)
- Siirt (TUR)
- Çankırı (TUR)
- Kayseri (TUR)
- Kütahya (TUR)
- Tunceli (TUR)
- Rize (TUR)
- Ankara (TUR)
- Çorum (TUR)
- Kahramanmaraş (TUR)
- İzmir (TUR)
- Niğde (TUR)
- Yalova (TUR)
- Gaziantep (TUR)
- Aydın (TUR)
- Elazığ (TUR)
- Düzce (TUR)
- Muş (TUR)
- Isparta (TUR)
- Adana (TUR)
- Antalya (TUR)
- Santa Cruz (BOL)
- Chuquisaca (BOL)
- Luanda (AGO)
- Cabinda (AGO)
- Bié (AGO)
- Namibe (AGO)
- Cunene (AGO)
- Lavalleja (URY)
- Salto (URY)
- Río Negro (URY)
- Rivera (URY)
- Soriano (URY)
- Cerro Largo (URY)
- Colonia (URY)
- San José (URY)
- Durazno (URY)
- Manica (MOZ)
- Niassa (MOZ)
- Zambézia (MOZ)
- Inhambane (MOZ)
- Sofala (MOZ)
- Tete (MOZ)
- Alaotra-Mangoro (MDG)
- Analanjirofo (MDG)
- Androy (MDG)
- Sofia (MDG)
- Betsiboka (MDG)
- Menabe (MDG)
- Bongolava (MDG)
- Melaky (MDG)
- Domagnano (SMR)
- Serravalle (SMR)
- Brussels Hoofdstedelijk (BEL)
- Wallonne Gewest (BEL)
- Vlaams Gewest (BEL)
- Lagos (NGA)
- Akwa Ibom (NGA)
- Adamawa (NGA)
- Oyo (NGA)
- Delta (NGA)
- Niger (NGA)
- Gombe (NGA)
- Rivers (NGA)
- Sokoto (NGA)
- South-West (CMR)
- Far North (CMR)
- West (CMR)
- South (CMR)
- Littoral (CMR)
- North (CMR)
- Karlovac (HRV)
- Varaždin (HRV)
- Vukovar-Syrmia (HRV)
- Republic of Mordovia (RUS)
- Nizhny Novgorod Oblast (RUS)
- Tomsk Oblast (RUS)
- Kirov Oblast (RUS)
- Kabardino-Balkaria (RUS)
- Khakassia (RUS)
- North Ossetia–Alania (RUS)
- Vladimir Oblast (RUS)
- Karachay-Cherkessia (RUS)
- North Kivu (COD)
- Lomami (COD)
- Équateur (COD)
- Lower Uele (COD)
- Kwilu (COD)
- South Kivu (COD)
- Ituri (COD)
- Tshuapa (COD)
- Lualaba (COD)
- Basse (GMB)
- Mansakonko (GMB)
- Kuntaur (GMB)
- Xiangkhouang (LAO)
- Xaisomboun (LAO)
- Xekong (LAO)
- Mombasa (KEN)
- Nandi (KEN)
- Kiambu (KEN)
- Trans Nzoia (KEN)
- Siaya (KEN)
- Busia (KEN)
- Mandera (KEN)
- Vihiga (KEN)
- Taita Taveta (KEN)
- Kilifi (KEN)
- Kericho (KEN)
- Kajiado (KEN)
- Machakos (KEN)
- Tharaka (KEN)
- Makueni (KEN)
- Meru (KEN)
- Embu (KEN)
- Nyamira (KEN)
- Kwale (KEN)
- Baringo (KEN)
- Bomet (KEN)
- Tana River (KEN)
- Garissa (KEN)
- Nairobi (KEN)
- Nakuru (KEN)
- Kirinyaga (KEN)
- Elgeyo-Marakwet (KEN)
- Isiolo (KEN)
- Bungoma (KEN)
- Kakamega (KEN)
- Samburu (KEN)
- Wajir (KEN)
- Murang'a (KEN)
- Kisii (KEN)
- West Pokot (KEN)
- Nyandarua (KEN)
- Torba (VUT)
- Rajshani (BGD)
- Barisal (BGD)
- Khulna (BGD)
- Sylhet (BGD)
- Rangpur (BGD)
- Chittagong (BGD)
- Omaheke (NAM)
- Omusati (NAM)
- Oshikoto (NAM)
- Ohangwena (NAM)
- Kavango (NAM)
- Hardap (NAM)
- Khomas (NAM)
- Karas (NAM)
- Otjozondjupa (NAM)
- Ad Dakhiliyah (OMN)
- Ash Sharqiyah (OMN)
- Al Batinah (OMN)
- São Lourenço dos Órgãos (CPV)
- São Vicente (CPV)
- Ribeira Brava (CPV)
- Mosteiros (CPV)
- Santa Catarina (CPV)
- Boa Vista (CPV)
- São Salvador do Mundo (CPV)
- Brava (CPV)
- BUCURESTI (ROU)
- HARGHITA (ROU)
- HUNEDOARA (ROU)
- COVASNA (ROU)
- GIURGIU (ROU)
- MURES (ROU)
- BRAILA (ROU)
- SATU MARE (ROU)
- CLUJ (ROU)
- VRANCEA (ROU)
- TIMIS (ROU)
- MARAMURES (ROU)
- ARGES (ROU)
- ARAD (ROU)
- CALARASI (ROU)
- ILFOV (ROU)
- BACAU (ROU)
- IASI (ROU)
- BISTRITA-NASAUD (ROU)
- DOLJ (ROU)
- SIBIU (ROU)
- BRASOV (ROU)
- OLT (ROU)
- SALAJ (ROU)
- ALBA (ROU)
- IALOMITA (ROU)
- PRAHOVA (ROU)
- TELEORMAN (ROU)
- Eastern Visayas (PHL)
- Mimaropa (PHL)
- Soccsksargen (PHL)
- CAR (PHL)
- Nong Khai Province (THA)
- Phayao Province (THA)
- Ang Thong Province (THA)
- Tak Province (THA)
- Chanthaburi Province (THA)
- Phra Nakhon Si Ayutthaya Province (THA)
- Chumphon Province (THA)
- Krabi Province (THA)
- Kanchanaburi Province (THA)
- Satun Province (THA)
- Yala Province (THA)
- Sa Kaeo Province (THA)
- Kamphaeng Phet Province (THA)
- Mukdahan Province (THA)
- Lopburi Province (THA)
- Chai Nat Province (THA)
- Amnat Charoen Province (THA)
- Nakhon Ratchasima Province (THA)
- Pathum Thani Province (THA)
- Bangkok (THA)
- Phatthalung Province (THA)
- Narathiwat Province (THA)
- Loei Province (THA)
- Chiang Mai Province (THA)
- Udon Thani Province (THA)
- Maha Sarakham Province (THA)
- Nakhon Phanom Province (THA)
- Surin Province (THA)
- Suphan Buri Province (THA)
- Samut Prakan Province (THA)
- Samut Sakhon Province (THA)
- Saraburi Province (THA)
- Chiang Rai Province (THA)
- Lamphun Province (THA)
- Si Sa Ket Province (THA)
- Nong Bua Lam Phu Province (THA)
- Buri Ram Province (THA)
- Lampang Province (THA)
- Uttaradit Province (THA)
- Phetchabun Province (THA)
- Trat Province (THA)
- Pattani Province (THA)
- Bueng Kan Province (THA)
- Nakhon Pathom Province (THA)
- Nakhon Sawan Province (THA)
- Nan Province (THA)
- Chaiyaphum Province (THA)
- Nakhon Nayok Province (THA)
- Mae Hong Son Province (THA)
- Nakhon Si Thammarat Province (THA)
- Sakon Nakhon Province (THA)
- Rayong Province (THA)
- Songkhla Province (THA)
- Sing Buri Province (THA)
- Prachuap Khiri Khan Province (THA)
- Trang Province (THA)
- Chon Buri Province (THA)
- Prachin Buri Province (THA)
- Samut Songkhram Province (THA)
- Khon Kaen Province (THA)
- Phrae Province (THA)
- Ranong Province (THA)
- Sukhothai Province (THA)
- Yasothon Province (THA)
- Ubon Ratchathani Province (THA)
- Phuket Province (THA)
- Phitsanulok Province (THA)
- Phetchaburi Province (THA)
- Chachoengsao Province (THA)
- Phichit Province (THA)
- Ratchaburi Province (THA)
- Surat Thani Province (THA)
- Roi Et Province (THA)
- Kalasin (THA)
- Nonthaburi Province (THA)
- Phangnga Province (THA)
- Leinster (IRL)
- Njombe (TZA)
- South Pemba (TZA)
- Dar es Salaam (TZA)
- Katavi (TZA)
- Kagera (TZA)
- Singida (TZA)
- Simiyu (TZA)
- Zanzibar Urban/West (TZA)
- Geita (TZA)
- Rukwa (TZA)
- Mbeya (TZA)
- Mara (TZA)
- Tanga (TZA)
- Mwanza (TZA)
- Manyara (TZA)
- Ratanakiri Province (KHM)
- Kampong Speu (KHM)
- Bantey Meanchey (KHM)
- Kampong Chhnang (KHM)
- Takeo (KHM)
- Koh Kong (KHM)
- Stung Treng (KHM)
- Preah Vihear (KHM)
- Southern (SLE)
- Northern (SLE)
- Eastern (SLE)
- Kindia (GIN)
- Nzerekore (GIN)
- Province 2 (NPL)
- Sudurpaschim (NPL)
- Lumbini (NPL)
- Gandaki (NPL)
- Taurage County (LTU)
- Marijampole County (LTU)
- Panevezys County (LTU)
- Alytus County (LTU)
- Wellington Region (NZL)
- Tasman Region (NZL)
- Manawatu-Wanganui Region (NZL)
- Southland Region (NZL)
- Chatham Islands Territory (NZL)
- Gisborne Region (NZL)
- Bay of Plenty Region (NZL)
- Taranaki Region (NZL)
- Marlborough Region (NZL)
- Canterbury Region (NZL)
- West Coast Region (NZL)
- Nelson Region (NZL)
- Gaga'ifomauga (WSM)
- Atua (WSM)
- Satupa'itea (WSM)
- Palauli (WSM)
- Vaisigano (WSM)
- Nisava District (SRB)
- Kolubara District (SRB)
- North Backa District (SRB)
- Zajecar District (SRB)
- South Backa District (SRB)
- North Banat District (SRB)
- Rasina District (SRB)
- Sumadija District (SRB)
- Moravica District (SRB)
- Triesenberg (LIE)
- Planken (LIE)
- Mauren (LIE)
- Balzers (LIE)
- Triesen (LIE)
- Northeast Greenland National Park (GRL)
- Sermersooq (GRL)
- Avannaata (GRL)
- Kujalleq (GRL)
- Qeqertalik (GRL)
- Qeqqata (GRL)
- Delta Amacuro (VEN)
- Aragua (VEN)
- Carabobo (VEN)
- Mérida (VEN)
- Táchira (VEN)
- Falcón (VEN)
- Portuguesa (VEN)
- Barinas (VEN)
- Apure (VEN)
- Guárico (VEN)
- Miranda (VEN)
- Distrito Capital (VEN)
- Anzoátegui (VEN)
- Dependencias Federales (VEN)
- Trujillo (VEN)
- La Guaira (VEN)
- Yaracuy (VEN)
- Au Cap (SYC)
- Cascade (SYC)
- Bel Ombre (SYC)
- Anse Boile (SYC)
- Baie Lazar (SYC)
- Mont Buxto (SYC)
- Baie Saint (SYC)
- Plaisance (SYC)
- Pointe La (SYC)
- Beau Vallo (SYC)
- Anse Royal (SYC)
- Adrar (DZA)
- Naâma (DZA)
- Bordj Bou Arreridj‎ (DZA)
- Tlemcen (DZA)
- Laghouat (DZA)
- Tissemsilt (DZA)
- Batna (DZA)
- Mascara (DZA)
- Tizi Ouzou (DZA)
- Gansu Province (CHN)
- Sichuan Province (CHN)
- Beijing Municipality (CHN)
- Liaoning Province (CHN)
- Taiwan Province (CHN)
- Shanghai Municipality (CHN)
- Shanxi Province (CHN)
- Qinghai Province (CHN)
- Shandong Province (CHN)
- Guangxi Zhuang Autonomous Region (CHN)
- Guizhou Province (CHN)
- Henan Province (CHN)
- Macau Special Administrative Region (CHN)
- Chongqing Municipality (CHN)
- Minsk (BLR)
- Northern Governorate (BHR)
- Qalyubia Governorate (EGY)
- Qena Governorate (EGY)
- Port Said Governorate (EGY)
- Minya Governate (EGY)
- Suez Governorate (EGY)
- Beheira Governorate (EGY)
- Kafr el-Sheikh Governorate (EGY)
- Alexandria Governorate (EGY)
- Chiba (JPN)
- Tokyo (JPN)
- Shizuoka (JPN)
- Mie Prefecture (JPN)
- Kagawa Prefecture (JPN)
- Shiga (JPN)
- Nagasaki Prefecture (JPN)
- Niigata (JPN)
- Hiroshima (JPN)
- Fukuoka Prefecture (JPN)
- Saitama (JPN)
- Hyogo Prefecture (JPN)
- Northern Bahr el Ghazal (SSD)
- Republic of Karakalpakstan (UZB)
- Finland Proper (FIN)
- Pirkanmaa (FIN)
- Ostrobothnia (FIN)
- Kainuu (FIN)
- Keski-Pohjanmaa (FIN)
- Northern Savonia (FIN)
- Kymenlaakso (FIN)
- Tavastia Proper (FIN)
- North Karelia (FIN)
- South Karelia (FIN)
- Central Finland (FIN)
- Satakunta (FIN)
- Southern Savonia (FIN)
- NORTH-EAST REGION (SGP)
- NORTH REGION (SGP)
- EAST REGION (SGP)
- Département des Nippes (HTI)
- Sud Department (HTI)
- Département du Sud-Est (HTI)
- Nord-Ouest Department (HTI)
- Département de l'Ouest (HTI)
- Mafraq (JOR)
- Madaba (JOR)
- Amman (JOR)
- Balqa (JOR)
- Karak (JOR)
- Zarqa (JOR)
- Ngarchelong (PLW)
- Koror (PLW)
- Ngaraard (PLW)
- Angaur (PLW)
- Sonsorol (PLW)
- Raa (MDV)
- Haa Dhaalu (MDV)
- Faafu (MDV)
- Lhaviyani (MDV)
- Vaavu (MDV)
- Centro Sur Province (GNQ)
- Bioko Sur (GNQ)
- Saint James Windward (KNA)
- Saint John Figtree (KNA)
- Saint Mary Cayon (KNA)
- Saint Paul Charlestown (KNA)
- Saint Paul Capisterre (KNA)
- Saint George Basseterre (KNA)
- Christ Church Nichola Town (KNA)
- Saint John Capisterre (KNA)
- Saint Thomas Lowland (KNA)
- Saint Thomas Middle Island (KNA)
- Saint Anne Sandy Point (KNA)
- Northern (FJI)
- Alta Verapaz (GTM)
- Chiquimula (GTM)
- Santa Rosa (GTM)
- Sololá (GTM)
- Totonicapán (GTM)
- Jutiapa (GTM)
- Quetzaltenango (GTM)
- Chimaltenango (GTM)
- Petén (GTM)
- San Marcos (GTM)
- Escuintla (GTM)
- Northeastern Region (ISL)
- Western Region (ISL)
- Federation of Bosnia and Herzegovina (BIH)
- Republika Srpska (BIH)
- Brčko District (BIH)
- Central Andros (BHS)
- Long Island (BHS)
- North Eleuthera (BHS)
- South Andros (BHS)
- Mayaguana (BHS)
- Crooked Island (BHS)
- Mangrove Cay (BHS)
- South Eleuthera (BHS)
- Central Abaco (BHS)
- Acklins (BHS)
- Berry Islands (BHS)
- San Salvador (BHS)
- Harbour Island (BHS)
- West Grand Bahama (BHS)
- City of Freeport (BHS)
- Inagua (BHS)
- Hope Town (BHS)
- Kgalagadi District (BWA)
- Ermera (TLS)
- Manufahi (TLS)
- Bobonaro (TLS)
- Liquiçá (TLS)
- Ainaro (TLS)
- Al Shamal (QAT)
- Al Daayen (QAT)
- Al Wakra (QAT)
- Al Sheehaniya (QAT)
- Al Rayyan (QAT)
- Danilovgrad Municipality (MNE)
- Budva Municipality (MNE)
- Podgorica Municipality (MNE)
- Bijelo Polje Municipality (MNE)
- Žabljak Municipality (MNE)
- Kolašin Municipality (MNE)
- Pljevlja Municipality (MNE)
- Nikšić Municipality (MNE)
- Gusinje Municipality (MNE)
- Tivat Municipality (MNE)
- Petnjica Municipality (MNE)
- Kotor Municipality (MNE)
- Berane Municipality (MNE)
- Herceg Novi Municipality (MNE)
- Enga Province (PNG)
- New Ireland Province (PNG)
- East Sepik Province (PNG)
- Western Province (PNG)
- Autonomous Region of Bougainville (PNG)
- Manus Province (PNG)
- Southern Highlands Province (PNG)
- Northern (Oro) Province (PNG)
- East New Britain Province (PNG)
- Milne Bay Province (PNG)
- Chimbu (Simbu) Province (PNG)
- Gulf Province (PNG)
- National Capital District (PNG)
- Hela Province (PNG)
- Eastern Highlands Province (PNG)
- Western Highlands Province (PNG)
- Farwaniya (KWT)
- Shirak (ARM)
- Lori (ARM)
- Guantánamo (CUB)
- Ciego de Avila (CUB)
- Pinar del Rio (CUB)
- Micoud (LCA)
- Soufrière (LCA)
- Laborie (LCA)
- Vieux Fort (LCA)
- Canaries (LCA)
- Contiguous Azerbaijan (AZE)
- Mokhotlong District (LSO)
- Butha-Buthe District (LSO)
- Quthing District (LSO)
- Thaba-Tseka District (LSO)
- Ouham-Pendé (CAF)
- Lobaye (CAF)
- Vakaga (CAF)
- Ombella-M'Poko (CAF)
- Nana-Mambéré (CAF)
- Nana-Grébizi (CAF)
- Quảng Trị (VNM)
- Lai Châu (VNM)
- Vĩnh Phúc (VNM)
- Bắc Giang (VNM)
- Hà Nam (VNM)
- Bắc Ninh (VNM)
- Bình Dương (VNM)
- Quảng Ninh (VNM)
- Hà Tĩnh (VNM)
- Yên Bái (VNM)
- Thái Bình (VNM)
- Côn Đảo (VNM)
- Hải Dương (VNM)
- Thái Nguyên (VNM)
- Quảng Nam (VNM)
- Hà Giang (VNM)
- Ho Chi Minh (VNM)
- Cà Mau (VNM)
- Đà Nẵng (VNM)
- Hòa Bình (VNM)
- Bình Định (VNM)
- AMAMBAY (PRY)
- SAN PEDRO (PRY)
- MISIONES (PRY)
- ALTO PARANA (PRY)
- PARAGUARI (PRY)
- Adrar (MRT)
- Hodh ech Chargui (MRT)
- Hodh el Gharbi (MRT)
- Gorgol (MRT)
- Riau (IDN)
- Papua (IDN)
- North Maluku (IDN)
- Gorontalo (IDN)
- West Nusa Tenggara (IDN)
- St. Brandon (MUS)
- Plaines Wilhems (MUS)
- Moka (MUS)
- Grand Port (MUS)
- Pamplemousses (MUS)
- Rivière du Rempart (MUS)
- Savanne (MUS)
- Black River (MUS)
- Minnesota (USA)
- Missouri (USA)
- Massachusetts (USA)
- Maryland (USA)
- Texas (USA)
- Utah (USA)
- Colorado (USA)
- Michigan (USA)
- South Dakota (USA)
- Louisiana (USA)
- California (USA)
- Virginia (USA)
- Alaska (USA)
- Iowa (USA)
- Kansas (USA)
- Florida (USA)
- Pennsylvania (USA)
- Mississippi (USA)
- New Jersey (USA)
- Ohio (USA)
- South Carolina (USA)
- Indiana (USA)
- Connecticut (USA)
- Puerto Rico (PRI)
- New Hampshire (USA)
- Wisconsin (USA)
- Oregon (USA)
- Alabama (USA)
- Nevada (USA)
- Hawaii (USA)
- Cayo (BLZ)
- Stann Creek (BLZ)
- Dagana (BTN)
- Trongsa (BTN)
- Bumthang (BTN)
- Haa (BTN)
- Trashigang (BTN)
- Kouilou (COG)
- Pointe-Noire (COG)
- Pool (COG)
- Cuvette (COG)
- Niari (COG)
- Brazzaville (COG)
- Gelderland (NLD)
- Utrecht (NLD)
- Beyrouth (LBN)
- Västra Götalands län (SWE)
- Jönköpings län (SWE)
- Västmanlands län (SWE)
- Jämtlands län (SWE)
- Norrbottens län (SWE)
- Sejong (KOR)
- Central (ZMB)
- Muchinga (ZMB)
- Northern (ZMB)
- Oti Region (GHA)
- Savannah Region (GHA)
- Ashanti Region (GHA)
- Western Region (GHA)
- Bono East Region (GHA)
- Aargau (CHE)
- Glarus (CHE)
- St. Gallen (CHE)
- Luzern (CHE)
- Schwyz (CHE)
- Solothurn (CHE)
- Basel-Stadt (CHE)
- Neuchâtel (CHE)
- Zug (CHE)
- Thurgau (CHE)
- Uri (CHE)
- Basel-Landschaft (CHE)
- Vaud (CHE)
- Ticino (CHE)
- Souss-Massa (MAR)
- Drâa-Tafilalet (MAR)
- Oriental (MAR)
- Tangier-Tetouan-Al Hoceima (MAR)
- Punjab (PAK)
- Dakar (SEN)
- Sedhiou (SEN)
- Ziguinchor (SEN)
- Saint Louis (SEN)
- Kedougou (SEN)
- Louga (SEN)
- Kolda (SEN)
- Fatick (SEN)
- Tambacounda (SEN)
- Thies (SEN)
- Diourbel (SEN)
- Kaffrine (SEN)
- Valmieras novads (LVA)
- Preiļu novads (LVA)
- Salaspils novads (LVA)
- Ludzas novads (LVA)
- Saulkrastu novads (LVA)
- Ropažu novads (LVA)
- Ventspils (LVA)
- Dienvidkurzemes novads (LVA)
- Cēsu novads (LVA)
- Alūksnes novads (LVA)
- Aizkraukles novads (LVA)
- Rogaland (NOR)
- Agder (NOR)
- Oslo (NOR)
- Møre og Romsdal (NOR)
- Troms og Finnmark (NOR)
- Trøndelag (NOR)
- Nord-Est (ITA)
- Isole (ITA)
- Centro (ITA)
- Nord-Ovest (ITA)
- Olomoucký kraj (CZE)
- Královéhradecký kraj (CZE)
- Zlínský kraj (CZE)
- Demerara-Mahaica (GUY)
- Upper Takutu-Upper Essequibo (GUY)
- Essequibo Islands-West Demerara (GUY)
- Upper Demerara-Berbice (GUY)
- Pomeroon-Supenaam (GUY)
- Saint Mary (ATG)
- Saint Philip (ATG)
- Saint John (ATG)
- Shiselweni (SWZ)
- Manzini (SWZ)
- Beneshangul Gumu (ETH)
- Dire Dawa (ETH)
- Afar (ETH)
- Somali (ETH)
- Tigray (ETH)
- Amhara (ETH)
- Addis Ababa (ETH)
- SNNPR (ETH)
- Gambela (ETH)
- Oromia (ETH)
- Canton Remich (LUX)
- Canton Mersch (LUX)
- Canton Echternach (LUX)
- Canton Grevenmacher (LUX)
- Free State (ZAF)
- Namu (MHL)
- Mili (MHL)
- Ebon (MHL)
- Majuro (MHL)
- Wotje (MHL)
- Aur (MHL)
- Santa Elena (ECU)
- Imbabura (ECU)
- Sucumbios (ECU)
- Tungurahua (ECU)
- Azuay (ECU)
- Carchi (ECU)
- Esmeraldas (ECU)
- Zamora Chinchipe (ECU)
- Cotopaxi (ECU)
- Pichincha (ECU)
- Galápagos (ECU)
- Manabi (ECU)
- Los Ríos (ECU)
- Morona Santiago (ECU)
- El Oro (ECU)
- Pastaza (ECU)
- Napo (ECU)
- Provincia Alajuela (CRI)
- Provincia San José (CRI)
- Provincia Heredia (CRI)
- Provincia Limón (CRI)
- Provincia Cartago (CRI)
- Provincia Puntarenas (CRI)
- Provincia Guanacaste (CRI)
- Queensland (AUS)
- New South Wales (AUS)
- Northern Territory (AUS)
- Western Australia (AUS)
- Nunavut (CAN)
- Prince Edward Island (CAN)
- Manitoba (CAN)
- Quebec (CAN)
- Alberta (CAN)
- Ontario (CAN)
- Nova Scotia (CAN)
- Saskatchewan (CAN)
- Northwest Territories (CAN)
- Yukon (CAN)
- Newfoundland and Labrador (CAN)
- Comarca Guna Yala (PAN)
- Comarca Emberá-Wounaan (PAN)
- Provincia de Coclé (PAN)
- Denguele (CIV)
- Goh-Djiboua (CIV)
- Woroba (CIV)
- Montagnes (CIV)
- Lagunes (CIV)
- District Autonome D'Abidjan (CIV)
- Comoe (CIV)
- Gaza (PSE)
- Birkirkara (MLT)
- Birgu (MLT)
- Swieqi (MLT)
- Gudja (MLT)
- Santa Venera (MLT)
- Xewkija (MLT)
- Mellieħa (MLT)
- Siġġiewi (MLT)
- Żejtun (MLT)
- Ghasri (MLT)
- Idleb (SYR)
- Sanaag (SOM)
- Middle Juba (SOM)
- Bakool (SOM)
- Sool (SOM)
- Bay (SOM)
- Togdheer (SOM)
- Syddanmark (DNK)
- Nordjylland (DNK)
- Sjælland (DNK)
- Dushanbe (TJK)
- South Darfur (SDN)
- River Nile (SDN)
- Khartoum (SDN)
- Gezira (SDN)
- Ras al-Khaimah (ARE)
- Fujairah (ARE)
- Dubai (ARE)
- Umm al-Quwain (ARE)
- Sharjah (ARE)
- Ajman (ARE)
- Abu Dhabi (ARE)
- Tillaberi (NER)
- Niamey (NER)
- Dossa (NER)
- Tahoua/Agadez (NER)
- Mwaro (BDI)
- Muyinga (BDI)
- Bururi (BDI)
- Makamba (BDI)
- Rutana (BDI)
- Cankuzo (BDI)
- Ngozi (BDI)
- Cibitoke (BDI)
- Muramvya (BDI)
- Kayanza (BDI)
- Gitega (BDI)
- Midlands (ZWE)
- Manicaland (ZWE)
- Harare (ZWE)
- Belait (BRN)
- Chiayi County (TWN)
- Yunlin County (TWN)
- Tainan (TWN)
- Changhua County (TWN)
- Nantou County (TWN)
- Chiayi (TWN)
- Wasit (IRQ)
- Maysan (IRQ)
- Al-Muthanna (IRQ)
- Southern Province (RWA)
- Koulikouro (MLI)
- Kayes (MLI)
- Kidal (MLI)
- Sikasso (MLI)
- Gao (MLI)
- Centre (BFA)
- Centre-Est (BFA)
- Est (BFA)
- Centre-Nord (BFA)
- Cascades (BFA)
- Liku (NIU)
- Hikutavake (NIU)
- Lakepa (NIU)
- Alofi North (NIU)
- Tuapa (NIU)
- Alofi South (NIU)
- Vaiea (NIU)
- Saint David (GRD)
- Saint John (GRD)
- Marowijne (SUR)
- Para (SUR)
- Commewijne (SUR)
- Wanica (SUR)
- Coronie (SUR)
- Sipaliwini (SUR)
- Distrito Nacional (DOM)
- Bahoruco (DOM)
- Santiago (DOM)
- La Altagracia (DOM)
- Valverde (DOM)
- El Seybo (DOM)
- Barahona (DOM)
- Hermanas (DOM)
- María Trinidad Sánchez (DOM)
- Santo Domingo (DOM)
- Azua (DOM)
- Santiago Rodríguez (DOM)
- San Juan (DOM)
- San José de Ocoa (DOM)
- Sánchez Ramírez (DOM)
- La Estrelleta (DOM)
- Samaná (DOM)
- Puerto Plata (DOM)
- Monte Cristi (DOM)
- Espaillat (DOM)
- Peravia (DOM)
- Duarte (DOM)
- San Cristóbal (DOM)
- Hato Mayor (DOM)
- Peloponisos-W. Greece & Ionian (GRC)
- Nueva Segovia (NIC)
- Carazo (NIC)
- Granada (NIC)
- South Atlantic Autonomous Region (NIC)
- Matagalpa (Departemento) (NIC)
- Jinotega (Departamento) (NIC)
- Rio San Juan (NIC)
- Masaya (NIC)
- Madriz (NIC)
- Chontales (NIC)
- Rivas (NIC)
- Managua (NIC)
- Boaco (NIC)
- Saint Patrick (VCT)
- Saint David (VCT)
- Saint Paul (DMA)
- Saint Joseph (DMA)
- Kyrenia (CYP)
- Paphos (CYP)
- Larnaca (CYP)
- Famagusta (CYP)
- Vorarlberg (AUT)
- Kärnten (AUT)
- Salzburg (AUT)
- Steiermark (AUT)
- Departamento de Ahuachapán (SLV)
- Departamento de Chalatenango (SLV)
- Moyen-Ogooué (GAB)
- Ogooué-Lolo (GAB)
- Ogooué-Ivindo	 (GAB)
- Haut-Ogooué (GAB)
- Central Province (LKA)
- Eastern Province (LKA)
- North Western Province (LKA)
- Southern Province (LKA)
- Uva Province (LKA)
- Northern Province (LKA)
- Réunion (REU)
- Holy See (VAT)
- British Virgin Islands (VGB)
- Wallis and Futuna Islands (WLF)
### Synced (fully rerated, new final) (355)

- Donetsk Oblast (UKR)
- Isle of Man (IMN)
- Pitcairn Islands (PCN)
- Agion Oros (GRC)
- Vermont (USA)
- La Roja (ARG)
- Lac (TCD)
- Haute-Kotto (CAF)
- Abkhazia (GEO)
- Batken Region (KGZ)
- Mbomou (CAF)
- Montserrat (MSR)
- Médéa (DZA)
- Volta Region (GHA)
- French Guiana (GUF)
- Logone Oriental (TCD)
- Maine (USA)
- Provincia de Darién (PAN)
- Guam (GUM)
- Ahafo Region (GHA)
- Haut-Mbomou (CAF)
- Logone Occidental (TCD)
- Souk Ahras (DZA)
- Tarija (BOL)
- Illinois (USA)
- British Columbia (CAN)
- Potosí (BOL)
- City of Zagreb (HRV)
- Ciudad Autónoma de Buenos Aires (ARG)
- Oruro (BOL)
- Chlef (DZA)
- Falkland Islands (Malvinas) (FLK)
- Cabo Delgado (MOZ)
- Ouaddaï (TCD)
- East (MKD)
- El Tarf (DZA)
- Guéra (TCD)
- Ennedi-Ouest (TCD)
- Bermuda (BMU)
- Oran (DZA)
- Bono Region (GHA)
- Deir-ez-Zor (SYR)
- Zlatibor District (SRB)
- Lower Juba (SOM)
- Southeast (MKD)
- Goias (BRA)
- Sila (TCD)
- Mamou (GIN)
- Ehime Prefecture (JPN)
- Bamingui-Bangoran (CAF)
- Batha (TCD)
- Dajabón (DOM)
- Salamat (TCD)
- Trarza (MRT)
- Djelfa (DZA)
- Ibaraki (JPN)
- Atakora (BEN)
- Camagüey (CUB)
- Blida (DZA)
- Tébessa (DZA)
- Osh Region (KGZ)
- Ennedi-Est (TCD)
- Nabatîyé (LBN)
- Pelagonia (MKD)
- Guangzhou Province (CHN)
- Primorje-Gorski Kotar (HRV)
- Brakna (MRT)
- Hong Kong Special Administrative Region (CHN)
- La Paz (BOL)
- Al-Qassim Region (SAU)
- Raska District (SRB)
- Pando (BOL)
- Eastern Region (GHA)
- Zulia (VEN)
- Talas Region (KGZ)
- Huila (COL)
- Jijel (DZA)
- Baa (MDV)
- Northern Region (GHA)
- Upper East Region (GHA)
- Az Zahirah (OMN)
- Hadjer-Lamis (TCD)
- Tochigi (JPN)
- Relizane (DZA)
- Kyzylorda Region (KAZ)
- Artigas (URY)
- Overijssel (NLD)
- Assaba (MRT)
- Borkou (TCD)
- Aileu (TLS)
- Benghazi (LBY)
- Donga (BEN)
- Skikda (DZA)
- Béchar (DZA)
- Mayotte (MYT)
- VASLUI (ROU)
- Kanifing (GMB)
- Ar-Raqqa (SYR)
- North Sinai Governorate (EGY)
- Northeast (MKD)
- Sétif (DZA)
- Khenchela (DZA)
- District of Mitrovica (XKX)
- N'Djamena Region (TCD)
- Mopti (MLI)
- Caprivi (NAM)
- Tiris Zemmour (MRT)
- Western North Region (GHA)
- Tbong Khmum (KHM)
- Mayo-Kebbi Est (TCD)
- Tiaret (DZA)
- Zanzibar North (TZA)
- Biskra (DZA)
- Sahel (BFA)
- Collines (BEN)
- M'Sila (DZA)
- Zagreb County (HRV)
- Ouargla (DZA)
- Plateau (BEN)
- Northern Borders Region (SAU)
- Istria (HRV)
- Toplica District (SRB)
- Mostaganem (DZA)
- Skopje (MKD)
- Nickerie (SUR)
- Lautém (TLS)
- Naryn Region (KGZ)
- Inchiri (MRT)
- Tuamasaga (WSM)
- Caquetá (COL)
- Pailin (KHM)
- Mono (BEN)
- Stockholms län (SWE)
- Bukhara Region (UZB)
- Gävleborgs län (SWE)
- Pcinja District (SRB)
- Provincia de Bocas del Toro (PAN)
- Beni (BOL)
- Aktobe Region (KAZ)
- Yunnan Province (CHN)
- Aleppo (SYR)
- New Taipei (TWN)
- Sanʿaʾ Governorate (YEM)
- Shimane (JPN)
- Balochistan (PAK)
- Jahra (KWT)
- La Vega (DOM)
- Bauchi (NGA)
- Ghardaia (DZA)
- Hsinchu (TWN)
- Manatuto (TLS)
- Cesar (COL)
- Madre de Dios (PER)
- Miyagi (JPN)
- Ingushetia (RUS)
- Berlin (DEU)
- Pirot District (SRB)
- Moravskoslezský kraj (CZE)
- Okinawa Prefecture (JPN)
- Kampong Cham (KHM)
- Tuva (RUS)
- Eastern (FJI)
- Vichada (COL)
- Oum El Bouaghi (DZA)
- Banjul (GMB)
- Fier (ALB)
- Grodno (BLR)
- Mubarak Al-Kabeer (KWT)
- Constantine (DZA)
- Aichi Prefecture (JPN)
- Kampong Thom (KHM)
- Hama (SYR)
- Prey Veng (KHM)
- Rodrigues (MUS)
- Jerusalem District (ISR)
- Imereti (GEO)
- Värmlands län (SWE)
- East Darfur (SDN)
- Muharraq Governorate (BHR)
- Luang Namtha (LAO)
- Eastern Region (SAU)
- Gorno-Badakhshan Autonomous Region (TJK)
- Central Darfur (SDN)
- Lubombo (SWZ)
- Yamagata (JPN)
- Galgaduud (SOM)
- Kouffo (BEN)
- Département de la Grande-Anse (HTI)
- Nariño (COL)
- Fujian Province (CHN)
- Savannakhet (LAO)
- Ouaka (CAF)
- Central Banat District (SRB)
- Hawalli (KWT)
- Gedo (SOM)
- Bor District (SRB)
- Al Madinah Region (SAU)
- Nouakchott (MRT)
- Kassala (SDN)
- Zanzibar South & Central (TZA)
- North Darfur (SDN)
- Liban-Sud (LBN)
- Sumy Oblast (UKR)
- Savanes Region (TGO)
- Santiago de Cuba (CUB)
- Tagant (MRT)
- Tamanrasset (DZA)
- Kratie (KHM)
- Kairouan (TUN)
- Praia (CPV)
- Zeeland (NLD)
- Sidi Bel Abbès (DZA)
- Santo Domingo de los Tsáchilas (ECU)
- Phongsaly (LAO)
- Rural Damascus (SYR)
- Najran Region (SAU)
- Brikama (GMB)
- Scotland (GBR)
- Faiyum Governorate (EGY)
- Guidimaka (MRT)
- West Backa District (SRB)
- Montana (BGR)
- Aïn Defla (DZA)
- Red Sea Governorate (EGY)
- Luxor Governate (EGY)
- Treinta y Tres (URY)
- Sa'dah Governorate (YEM)
- Mila (DZA)
- Borgou (BEN)
- Hokkaido (JPN)
- Battambang (KHM)
- Riyadh Region (SAU)
- Guelma (DZA)
- Centre Department (HTI)
- Jablanica District (SRB)
- Guelmim-Oued Noun (MAR)
- Khyber Pakhtunkhwa (PAK)
- Al Jawf Region (SAU)
- Aiga-i-le-Tai (WSM)
- Ventspils novads (LVA)
- Upper Uele (COD)
- Kaolack (SEN)
- Guanajuato (MEX)
- Departamento de La Unión (SLV)
- Blue Nile (SDN)
- Bissau (GNB)
- Hovedstaden (DNK)
- New Valley Governorate (EGY)
- Al-Basrah (IRQ)
- Shabwah Governorate (YEM)
- White Nile (SDN)
- Saïda (DZA)
- El Bayadh (DZA)
- Kandal (KHM)
- Dalarnas län (SWE)
- District of Gjilan (XKX)
- Mizdah (LBY)
- Misratah (LBY)
- South Sinai Governorate (EGY)
- Taipei (TWN)
- Matsu Islands (TWN)
- Edo (NGA)
- Samtskhe–Javakheti (GEO)
- Sughd Region (TJK)
- Region of Prešov (SVK)
- Oshana (NAM)
- City of Kigali (RWA)
- Issyk-Kul Region (KGZ)
- Bagmati (NPL)
- South Banat District (SRB)
- Cochabamba (BOL)
- Saint Ann (JAM)
- Kaohsiung (TWN)
- Dakhla-Oued Ed-Dahab (MAR)
- Bayan-Ölgii (MNG)
- Boumerdès (DZA)
- Gagauzia (MDA)
- Janjanbureh (GMB)
- Tindouf (DZA)
- Brest (BLR)
- LISBOA (PRT)
- Sisak-Moslavina (HRV)
- Macva District (SRB)
- Hải Phòng (VNM)
- Sacatepéquez (GTM)
- Hiiraan (SOM)
- Karnali (NPL)
- Bujumbura Rural (BDI)
- Upper West Region (GHA)
- West Darfur (SDN)
- Krapina-Zagorje (HRV)
- Northland Region (NZL)
- Nampula (MOZ)
- Sanʿaʾ (YEM)
- Departamento de La Paz (SLV)
- Gedaref (SDN)
- Ahmadi (KWT)
- Bolikhamsai (LAO)
- Hebei Province (CHN)
- Cañar (ECU)
- Mambéré-Kadéï (CAF)
- Region of Banská Bystrica (SVK)
- Retalhuleu (GTM)
- Ribeira Grande (CPV)
- Bayankhongor (MNG)
- Central Kasai (COD)
- Osaka Prefecture (JPN)
- Damascus (SYR)
- Al Asimah (KWT)
- Innlandet (NOR)
- Bjelovar-Bilogora (HRV)
- Lahij Governorate (YEM)
- West Kordofan (SDN)
- Al Jifarah (LBY)
- Ústecký kraj (CZE)
- Tanganyika (COD)
- Algiers (DZA)
- Syunik (ARM)
- Kara Region (TGO)
- Al Sharqia Governorate (EGY)
- Illizi (DZA)
- Provincia de Veraguas (PAN)
- North East Region (GHA)
- Ulster (IRL)
- CANINDEYU (PRY)
- Guatemala (GTM)
- Colón Province (PAN)
- Kayin (MMR)
- Florida (URY)
- Independencia (DOM)
- Príncipe Province (STP)
- Lower Shebelle (SOM)
- Sangha-Mbaéré (CAF)
- Jiwaka Province (PNG)
- San Pedro de Macorís (DOM)
- Flores (URY)
- Siparia (TTO)
- Luang Prabang (LAO)
- Kirundo (BDI)
- Faranah (GIN)
- Matam (SEN)
- Ash Shati' (LBY)
- Beni Suef Governorate (EGY)
- Zhemgang (BTN)
- Sóc Trăng (VNM)
- Matrouh Governorate (EGY)
- Mejit (MHL)
- Huánuco (PER)
- Bamako (MLI)
- Dakahlia Governorate (EGY)
- Belgrade (SRB)
- ‘Adan Governorate (YEM)
- Tshopo (COD)
- Virovitica-Podravina (HRV)
- North Kordofan (SDN)

Commit: a5c1a7a6 (data+report; this line records the data commit hash)


## Amendment — follow-up rerate under fresh $10 cap (2026-12-07)

Run: `dossier-quality-rerate-adm1-20261130` resumed twice (same run dir,
seed 20261127, alpha 0.20/0.08/0.05, parent + 2 frozen siblings). Final
commit: see last line (two commits: data+code, then hash record).

### Follow-up 1 — partner-recomputation incident (discarded, mostly)

The resume recomputed partners from live (already-synced) data, so it
re-rated 81 already-synced units with new partners and 15 uncovered
units with non-frozen partners. Killed at cumulative $12.0120
(session spend $2.0100, 423 calls). Per supervisor decision, only the
13 correctly-partnered uncovered units + the Bolívar partial
completion were kept ($0.3665); the other 344 calls ($1.6435) were
reverted in `pair-history.json` (backup in
`runs/.../pre-followup-backup/`; discarded files quarantined in
`runs/.../discarded-followup-20261130/`). Fix: seeds/priority/partners
now come from `runs/.../frozen-presync.json` (pre-sync a5c1a7a6^
scores) in `dossier_quality_rerate.py`; schedule validated offline
(8,046 total triples, 0 new triples for already-synced focals).

### Follow-up 2 — frozen-partner rerun (adopted)

Resumed from the cleaned history (2,180 iterations), stopped by the
orchestrator at cumulative $10.9267 (session spend $0.5582, 116
calls, iterations 2181–2296). 19 more units fully covered
(Elbasan, Al Jabal al Akhdar, South Kazakhstan Region, Al Bahah
Region, Rocha, Dubrovnik-Neretva, Osijek-Baranja, Svay Rieng,
Kankan, Va'a-o-Fonoti, Pomoravlje District, Kanagawa, Holguín,
Dakhlet Nouadhibou, Gilgit-Baltistan, Azad Kashmir, Jihočeský kraj,
Středočeský kraj, Saint Mark) + 14 kept from follow-up 1 = **33 new
finals synced** (score = iterativeScore = rerate_final, band
re-derived, provenance recorded). Canton Capellen is the new partial
(2/6 pairs) — keeps its previous final. Transport failures: **0**
over all 2,296 iterations (ok 1,959, rejected 337; rejected = parse
failures, no update applied, per protocol one attempt per pairing).

### Counts / cost

- Fully rerated total: **388 / 1,352** written units (355 + 33).
- Still uncovered by name: **964** units (963 never reached + Canton
  Capellen partial) — full list below; machine record in
  `analysis/dossier_quality_rerate_adm1.json` (`per_unit`) and
  `research/dossier-quality-manifest-adm1.json` (`rerate_uncovered`).
- Rerate spend: rerate-1 $10.0020 + follow-up-1 kept $0.3665 +
  follow-up-1 discarded $1.6435 + follow-up-2 $0.5582 = **$12.5702**.
- Cap overshoots (both follow-ups): follow-up 1 ran to cumulative
  $12.0120 before the kill; follow-up 2 was stopped at cumulative
  $10.9267 after the orchestrator flagged the fresh-cap accounting
  late (session spends were $2.0100 and $0.5582 against a fresh $10
  session cap; cumulative totals exceeded the original $10.00 line).
- Leak gate: rerate preflight passed all 1,352 dossiers (no
  gap_leak exclusions), so no leak-repair lane was needed this pass.

### Build / tests / deploy

- `tools/build_data.py` → OK (233 countries, 3241 admin1 units;
  ranks, meta and `divisionSpread` re-derived from the new scores).
- `tools.test_freeze_paths`, `tools.test_instruments`,
  `tools.test_pipeline_invariants` → 40 tests OK.
- Cache tokens: `js/app.js` data files + `index.html` script
  `v=20261130d` → `v=20261130e`.
- Credential gate: `/tmp/.openrouter_key` present, mode 600, read by
  the provider adapter only; zero key matches in the staged diff.

### Still uncovered by name (964, previous final kept)

- 'Amran Governorate (YEM)
- 'Asir Region (SAU)
- 'Eua (TON)
- ALTO PARAGUAY (PRY)
- ASUNCION (PRY)
- Aakkâr (LBN)
- Abyei PCA (SDN)
- Acquaviva (SMR)
- Ad Dali' Governorate (YEM)
- Adamaoua (CMR)
- Addu (MDV)
- Adjara (GEO)
- Adıyaman (TUR)
- Agaléga (MUS)
- Ailuk (MHL)
- Airai (PLW)
- Ajloun (JOR)
- Akita (JPN)
- Akmola Region (KAZ)
- Al Jawf Governorate (YEM)
- Al Khor and Al Thakhira (QAT)
- Al Mahrah Governorate (YEM)
- Al Mahwit Governorate (YEM)
- Al Marj (LBY)
- Al Marqab (LBY)
- Al Wusta (OMN)
- Al-Anbar (IRQ)
- Al-Qadisiyah (IRQ)
- Al-Sulaimaniyah (IRQ)
- Almaty (KAZ)
- Almaty Region (KAZ)
- Altai Krai (RUS)
- Amazonas (VEN)
- Amazonas (COL)
- Amoron'i Mania (MDG)
- Amur Oblast (RUS)
- An Giang (VNM)
- An Nuqat al Khams (LBY)
- An-Najaf (IRQ)
- Analamanga (MDG)
- Ancash (PER)
- Andijan Region (UZB)
- Andrijevica Municipality (MNE)
- Anhui Province (CHN)
- Annaba (DZA)
- Anosy (MDG)
- Anse Aux P (SYC)
- Anse Etoil (SYC)
- Aomori (JPN)
- Appenzell Ausserrhoden (CHE)
- Appenzell Innerrhoden (CHE)
- Aqaba (JOR)
- Aragatsotn (ARM)
- Aragón (ESP)
- Arequipa (PER)
- Arkhangai (MNG)
- Arkhangelsk Oblast (RUS)
- Armavir (ARM)
- Artemisa (CUB)
- Aruba (ABW)
- Arusha (TZA)
- Astana (KAZ)
- Aswan Governorate (EGY)
- Asyut Governorate (EGY)
- Atlántida (HND)
- Atsimo-Andrefana (MDG)
- Atsinanana (MDG)
- Attapeu (LAO)
- Attard (MLT)
- Attica (GRC)
- Atyrau Region (KAZ)
- Auckland Region (NZL)
- Augšdaugavas novads (LVA)
- Avatele (NIU)
- Awdal (SOM)
- Ayeyarwady (MMR)
- Az Zawiyah (LBY)
- Aïn Témouchent (DZA)
- BOQUERON (PRY)
- BOTOSANI (ROU)
- BRAGANÃA (PRT)
- BUZAU (ROU)
- Babil (IRQ)
- Badakhshan (AFG)
- Baghdad (IRQ)
- Bago (MMR)
- Bahia (BRA)
- Baja California (MEX)
- Baja Verapaz (GTM)
- Bali (IDN)
- Balkh (AFG)
- Balvu novads (LVA)
- Banadir (SOM)
- Bangui (CAF)
- Bar Municipality (MNE)
- Barbuda (ATG)
- Barina-Waini (GUY)
- Bas-Sassandra (CIV)
- Bauskas novads (LVA)
- Bay Islands (HND)
- Bejaia (DZA)
- Belize (BLZ)
- Bengkulu (IDN)
- Bengo (AGO)
- Benguela (AGO)
- Benue (NGA)
- Berat (ALB)
- Bern (CHE)
- Biminis (BHS)
- Bioko Norte (GNQ)
- Black Point (BHS)
- Blekinge län (SWE)
- Boke (GIN)
- Bolama (GNB)
- Borgo Maggiore (SMR)
- Bormla (MLT)
- Borsod-Abaúj-Zemplén (HUN)
- Boucle du Mouhoun (BFA)
- Branicevo District (SRB)
- Bremen (DEU)
- Brokopondo (SUR)
- Brunei-Muara (BRN)
- Bubanza (BDI)
- Bulawayo (ZWE)
- Burgas (BGR)
- Burgenland (AUT)
- Busan (KOR)
- Bà Rịa–Vũng Tàu (VNM)
- Béni Mellal-Khénifra (MAR)
- Béqaa (LBN)
- Bình Phước (VNM)
- Bình Thuận (VNM)
- Bạc Liêu (VNM)
- Bắc Kạn (VNM)
- Bến Tre (VNM)
- CAAGUAZU (PRY)
- CAAZAPA (PRY)
- CARAS-SEVERIN (ROU)
- CASTELO BRANCO (PRT)
- CENTRAL (PRY)
- CENTRAL REGION (SGP)
- CONCEPCION (PRY)
- CONSTANTA (ROU)
- CORDILLERA (PRY)
- Cacheu (GNB)
- Cairo Governorate (EGY)
- Cajamarca (PER)
- Calabarzon (PHL)
- Cantabria (ESP)
- Cantemir (MDA)
- Canton Capellen (LUX)
- Canton Clervaux (LUX)
- Canton Diekirch (LUX)
- Canton Esch-sur-Alzette (LUX)
- Canton Luxembourg (LUX)
- Canton Redange (LUX)
- Canton Vianden (LUX)
- Canton Wiltz (LUX)
- Cao Bằng (VNM)
- Capital Governorate (BHR)
- Caraga (PHL)
- Casablanca-Settat (MAR)
- Castries (LCA)
- Cat Island (BHS)
- Cataluña/Catalunya (ESP)
- Cauca (COL)
- Central (FJI)
- Central District (BWA)
- Central Java (IDN)
- Central Kalimantan (IDN)
- Central Luzon (PHL)
- Central Region (GHA)
- Central Region (MWI)
- Centrale Region (TGO)
- Centre-Ouest (BFA)
- Centre-Sud (BFA)
- Cetinje Municipality (MNE)
- Chaguanas (TTO)
- Chaharmahal and Bakhtiari (IRN)
- Charlotte (VCT)
- Chelyabinsk Oblast (RUS)
- Chiesanuova (SMR)
- Chin (MMR)
- Chinandega (NIC)
- Chisinau (MDA)
- Chobe District (BWA)
- Choiseul (SLB)
- Choiseul (LCA)
- Choluteca (HND)
- Christ Church (BRB)
- Chukha (BTN)
- Chuuk (FSM)
- Chuy Region (KGZ)
- Cienfuegos (CUB)
- Città di San Marino (SMR)
- Clarendon (JAM)
- Comarca Ngäbe-Buglé (PAN)
- Conakry (GIN)
- Connacht (IRL)
- Cook Islands (COK)
- Copperbelt (ZMB)
- Corozal (BLZ)
- Crete (GRC)
- Cross River (NGA)
- Cuando Cubango (AGO)
- Cuanza Norte (AGO)
- Cuyuni-Mazaruni (GUY)
- Cần Thơ (VNM)
- DAMBOVITA (ROU)
- Damietta Governorate (EGY)
- Darkhan-Uul (MNG)
- Dasoguz (TKM)
- Davao Region (PHL)
- Daykundi (AFG)
- Denigomodu (NRU)
- Dennery (LCA)
- Departamento de Cabañas (SLV)
- Departamento de Cuscatlán (SLV)
- Departamento de Morazán (SLV)
- Departamento de San Miguel (SLV)
- Departamento de San Salvador (SLV)
- Departamento de Santa Ana (SLV)
- Departamento de Sonsonate (SLV)
- Departamento de Usulután (SLV)
- Dhaalu (MDV)
- Dhaka (BGD)
- Dhi Qar (IRQ)
- Dhofar (OMN)
- Dili (TLS)
- Dingli (MLT)
- District Autonome De Yamoussoukro (CIV)
- District of Ferizaj (XKX)
- District of Gjakova (XKX)
- District of Peja (XKX)
- District of Prishtina (XKX)
- District of Prizren (XKX)
- Districts of Republican Subordination (TJK)
- Diyala (IRQ)
- Dobeles novads (LVA)
- Dodoma (TZA)
- Doha (QAT)
- Dornogovi (MNG)
- Drochia (MDA)
- Durango (MEX)
- Durrës (ALB)
- East (CMR)
- East Berbice-Corentyne (GUY)
- East Grand Bahama (BHS)
- East Java (IDN)
- East Nusa Tenggara (IDN)
- Eastern (ZMB)
- Eastern Province (RWA)
- Eastern Region (UGA)
- Edirne (TUR)
- Egean (GRC)
- El Paraíso (HND)
- El Progreso (GTM)
- Enugu (NGA)
- Epirus-Western Macedonia (GRC)
- Erbil (IRQ)
- Erongo (NAM)
- Ewa (NRU)
- Exuma (BHS)
- FARO (PRT)
- Fa'asaleleage (WSM)
- Falesti (MDA)
- Fars (IRN)
- Fejér (HUN)
- Fergana Region (UZB)
- Fez-Meknes (MAR)
- Fiorentino (SMR)
- Flacq (MUS)
- Flevoland (NLD)
- Fryslân (NLD)
- Fukui Prefecture (JPN)
- Fukushima (JPN)
- GALATI (ROU)
- GORJ (ROU)
- GUAIRA (PRY)
- GUARDA (PRT)
- Gaafu Dhaalu (MDV)
- Gabrovo (BGR)
- Gabu (GNB)
- Gabès (TUN)
- Gafsa (TUN)
- Gaga'emauga (WSM)
- Galicia (ESP)
- Gasa (BTN)
- Gaza (MOZ)
- Gegharkunik (ARM)
- Genève (CHE)
- Ghadamis (LBY)
- Ghajnsielem (MLT)
- Ghanzi District (BWA)
- Gharbiyya Governorate (EGY)
- Ghat (LBY)
- Gia Lai (VNM)
- Gibraltar (GIB)
- Gifu Prefecture (JPN)
- Giza Governorate (EGY)
- Gjirokastër (ALB)
- Glacis (SYC)
- Golestan (IRN)
- Gomel (BLR)
- Gotlands län (SWE)
- Grand Anse (SYC)
- Grand Bassa (LBR)
- Grand Cape Mount (LBR)
- Grand Cay (BHS)
- Grand Gedeh (LBR)
- Granma (CUB)
- Graubünden (CHE)
- Greater Accra Region (GHA)
- Grenadines (VCT)
- Gros Islet (LCA)
- Guadeloupe (GLP)
- Guaviare (COL)
- Guayas (ECU)
- Gulbenes novads (LVA)
- Gunma (JPN)
- Gyeonggi (KOR)
- Győr-Moson-Sopron (HUN)
- Gżira (MLT)
- Haa Alif (MDV)
- Hadhramaut (YEM)
- Haifa (ISR)
- Hainan Province (CHN)
- Hakkâri (TUR)
- Hakupu (NIU)
- Hallands län (SWE)
- Hamadan (IRN)
- Haut-Katanga (COD)
- Haut-Lomami (COD)
- Hauts-Bassins (BFA)
- Havana (CUB)
- Hawke's Bay Region (NZL)
- Heilongjiang Province (CHN)
- Hlavní město Praha (CZE)
- Homa Bay (KEN)
- Hormozgan (IRN)
- Houaphan (LAO)
- Hovsgel (MNG)
- Hsinchu County (TWN)
- Hualien County (TWN)
- Huambo (AGO)
- Huehuetenango (GTM)
- Hunan Province (CHN)
- Hà Nội	 (VNM)
- Hưng Yên (VNM)
- Hậu Giang (VNM)
- Ialoveni (MDA)
- Ihorombe (MDG)
- Inner Mongolia Autonomous Region (CHN)
- Irbid (JOR)
- Iringa (TZA)
- Isabel (SLB)
- Isfahan (IRN)
- Ishikawa Prefecture (JPN)
- Islamabad Capital Territory (PAK)
- Isle of Youth (CUB)
- Ismailia Governorate (EGY)
- Itasy (MDG)
- Ivano-Frankivsk Oblast (UKR)
- Iwate (JPN)
- Izabal (GTM)
- Jakarta Special Capital Region (IDN)
- Jalapa (GTM)
- Jambyl Region (KAZ)
- Jelgavas (LVA)
- Jelgavas novads (LVA)
- Jendouba (TUN)
- Jerash (JOR)
- Jewish Autonomous Oblast (RUS)
- Jhārkhand (IND)
- Jiangsu Province (CHN)
- Jiangxi Province (CHN)
- Jihomoravský kraj (CZE)
- Jilin Province (CHN)
- Jizzakh Region (UZB)
- Jonglei (SSD)
- Jowzjan (AFG)
- Junín (PER)
- Jura (CHE)
- Jēkabpils novads (LVA)
- Jūrmalas (LVA)
- Kabul (AFG)
- Kachin (MMR)
- Kagoshima Prefecture (JPN)
- Kakheti (GEO)
- Kalmar län (SWE)
- Kamchatka Krai (RUS)
- Kampot (KHM)
- Kapisa (AFG)
- Karaganda Region (KAZ)
- Karbala (IRQ)
- Kardzhali (BGR)
- Karlovarský kraj (CZE)
- Kasserine (TUN)
- Kaunas County (LTU)
- Kayah (MMR)
- Kayangel (PLW)
- Keelung (TWN)
- Kelantan (MYS)
- Kep (KHM)
- Kerman (IRN)
- Kermanshah (IRN)
- Keserwan-Jbeil (LBN)
- Kgatleng District (BWA)
- Khammouane (LAO)
- Kharkiv Oblast (UKR)
- Khatlon Region (TJK)
- Khmelnytskyi Oblast (UKR)
- Khovd (MNG)
- Khuzestan (IRN)
- Khánh Hòa (VNM)
- Kigoma (TZA)
- Kilimanjaro (TZA)
- Kinshasa (COD)
- Kirkop (MLT)
- Kirkuk (IRQ)
- Kisumu (KEN)
- Kitui (KEN)
- Kié-Ntem Province (GNQ)
- Kiên Giang (VNM)
- Klaipeda County (LTU)
- Kochi Prefecture (JPN)
- Kogi (NGA)
- Kohgiluyeh and Boyer-Ahmad (IRN)
- Kon Tum (VNM)
- Koprivnica-Križevci (HRV)
- Kostanay Region (KAZ)
- Kraj Vysočina (CZE)
- Krasnodar Krai (RUS)
- Kronobergs län (SWE)
- Kuala Lumpur (MYS)
- Kuldīgas novads (LVA)
- Kumamoto (JPN)
- Kunene (NAM)
- Kurdistan (IRN)
- Kwango (COD)
- Kwara (NGA)
- Kweneng District (BWA)
- Kyiv (UKR)
- Kyiv Oblast (UKR)
- Kyoto Prefecture (JPN)
- Kébili (TUN)
- LEIRIA (PRT)
- La Libertad (SLV)
- La RiviÃ¨re (SYC)
- La Romana (DOM)
- Laamu (MDV)
- Lacs (CIV)
- Lae (MHL)
- Laikipia (KEN)
- Lakes (SSD)
- Lampung (IDN)
- Lapland (FIN)
- Las Tunas (CUB)
- Lattakia (SYR)
- Lebap (TKM)
- Leribe District (LSO)
- Liberecký kraj (CZE)
- Liepājas (LVA)
- Lija (MLT)
- Lika-Senj (HRV)
- Limbažu novads (LVA)
- Lindi (TZA)
- Litoral Province (GNQ)
- Littoral (BEN)
- Lofa (LBR)
- Loja (ECU)
- Long An (VNM)
- Luapula (ZMB)
- Lusaka (ZMB)
- Lviv Oblast (UKR)
- Lào Cai (VNM)
- Līvānu novads (LVA)
- Lạng Sơn (VNM)
- MEHEDINTI (ROU)
- Ma'an (JOR)
- Macedonia-Thrace (GRC)
- Madhya Pradesh (IND)
- Madonas novads (LVA)
- Magdalena (COL)
- Magway (MMR)
- Mahaica-Berbice (GUY)
- Mai-Ndombe (COD)
- Makefu (NIU)
- Makira (SLB)
- Malaita (SLB)
- Malampa (VUT)
- Malanje (AGO)
- Malatya (TUR)
- Maldonado (URY)
- Malé (MDV)
- Manchester (JAM)
- Mandalay (MMR)
- Mangystau Region (KAZ)
- Maputo (MOZ)
- Maradi (NER)
- Margibi (LBR)
- Mari El (RUS)
- Markazi (IRN)
- Marrakech-Safi (MAR)
- Marsabit (KEN)
- Mary (TKM)
- Maryland (LBR)
- Maseru District (LSO)
- Mashonaland Central (ZWE)
- Mashonaland East (ZWE)
- Mashonaland West (ZWE)
- Masvingo (ZWE)
- Matabeleland North (ZWE)
- Matabeleland South (ZWE)
- Matanzas (CUB)
- Matsiatra Ambony (MDG)
- Mayabeque (CUB)
- Meemu (MDV)
- Mexico (MEX)
- Miaoli County (TWN)
- Middle Shebelle (SOM)
- Midtjylland (DNK)
- Minsk City (BLR)
- Miyazaki Prefecture (JPN)
- Mogilev (BLR)
- Mohale's Hoek District (LSO)
- Mojkovac Municipality (MNE)
- Mon (MMR)
- Monaco (MCO)
- Mondulkiri (KHM)
- Monseñor Nouel (DOM)
- Monte Plata (DOM)
- Montevideo (URY)
- Montserrado (LBR)
- Monufia Governorate (EGY)
- Moore's Island (BHS)
- Morogoro (TZA)
- Moscow (RUS)
- Moscow Oblast (RUS)
- Mqabba (MLT)
- Msida (MLT)
- Mtskheta-Mtianeti (GEO)
- Mtwara (TZA)
- Mudug (SOM)
- Munster (IRL)
- Murmansk Oblast (RUS)
- Murzuq (LBY)
- Muscat (OMN)
- Mutalau (NIU)
- Mykolaiv Oblast (UKR)
- Mymensingh (BGD)
- Médenine (TUN)
- Mārupes novads (LVA)
- Mġarr (MLT)
- NEAMT (ROU)
- Nabeul (TUN)
- Nagano (JPN)
- Nam Định (VNM)
- Namangan Region (UZB)
- Namukulu (NIU)
- Nanumea (TUV)
- Nara Prefecture (JPN)
- Navoiy Region (UZB)
- Naxxar (MLT)
- Negeri Sembilan (MYS)
- Nevşehir (TUR)
- New Providence (BHS)
- Nghệ An (VNM)
- Ngounié (GAB)
- Nibok (NRU)
- Nicosia (CYP)
- Nidwalden (CHE)
- Ninawa (IRQ)
- Ningxia Ningxia Hui Autonomous Region (CHN)
- Ninh Bình (VNM)
- Ninh Thuận (VNM)
- Nisporeni (MDA)
- Noonu (MDV)
- Nord (BFA)
- Nord-Ubangi (COD)
- Nordland (NOR)
- Nordrhein-Westfalen (DEU)
- North Carolina (USA)
- North Carribean Coast Autonomous Region (NIC)
- North Central Province (LKA)
- North Gyeongsang (KOR)
- North Hwanghae (PRK)
- North Kalimantan (IDN)
- North Kazakhstan Region (KAZ)
- North Khorasan (IRN)
- North Pemba (TZA)
- North Pyongan (PRK)
- North Sumatra (IDN)
- North-East District (BWA)
- North-West District (BWA)
- North-Western (ZMB)
- Northern (SDN)
- Northern Ireland (GBR)
- Northern Ostrobothnia (FIN)
- Northern Province (RWA)
- Northern Region (MWI)
- Nukufetau (TUV)
- Nukulaelae (TUV)
- Nyanga (GAB)
- Nyeri (KEN)
- Nógrád (HUN)
- Oberösterreich (AUT)
- Obwalden (CHE)
- Ocnita (MDA)
- Ocotepeque (HND)
- Oddar Meanchey (KHM)
- Odessa Oblast (UKR)
- Ogooué-Maritime (GAB)
- Ogres novads (LVA)
- Oita (JPN)
- Okayama Prefecture (JPN)
- Olancho (HND)
- Orellana (ECU)
- Orhei (MDA)
- Orkhon (MNG)
- Osmaniye (TUR)
- Otago Region (NZL)
- Oudomxay (LAO)
- Outer Isla (SYC)
- PORTO (PRT)
- Paola (MLT)
- Paramaribo (SUR)
- Pardubický kraj (CZE)
- Paro (BTN)
- Parwan (AFG)
- Paul (CPV)
- Paysandú (URY)
- Pazardzhik (BGR)
- País Vasco/Euskadi (ESP)
- Pedernales (DOM)
- Penang (MYS)
- Penghu (TWN)
- Penza Oblast (RUS)
- Perm Krai (RUS)
- Pernik (BGR)
- Pest (HUN)
- Phnom Penh (KHM)
- Phoenix Islands (KIR)
- Phú Thọ (VNM)
- Phú Yên (VNM)
- Pietà (MLT)
- Pingtung County (TWN)
- Plateau Central (BFA)
- Plateaux (COG)
- Plateaux Region (TGO)
- Plav Municipality (MNE)
- Plužine Municipality (MNE)
- Plzeňský kraj (CZE)
- Podunavlje District (SRB)
- Point Fortin (TTO)
- Poltava Oblast (UKR)
- Port Glaud (SYC)
- Port Louis (MUS)
- Port of Spain (TTO)
- Potaro-Siparuni (GUY)
- Požega-Slavonia (HRV)
- Principado de Asturias (ESP)
- Province 1 (NPL)
- Provincia de Chiriquí (PAN)
- Provincia de Herrera (PAN)
- Provincia de Los Santos (PAN)
- Provincia de Panamá (PAN)
- Provincia de Panamá Oeste (PAN)
- Pskov Oblast (RUS)
- Puebla (MEX)
- Punakha (BTN)
- Pursat (KHM)
- Putrajaya (MYS)
- Pwani (TZA)
- Pyongyang (PRK)
- Qacha's Nek District (LSO)
- Qala (MLT)
- Qazvin (IRN)
- Qormi (MLT)
- Quiché (GTM)
- Quinara (GNB)
- Quintana Roo (MEX)
- Quneitra (SYR)
- Quảng Bình (VNM)
- Quảng Ngãi (VNM)
- RIscani (MDA)
- Rabat-Salé-Kenitra (MAR)
- Ragged Island (BHS)
- Rakhine (MMR)
- Raymah Governorate (YEM)
- Razgrad (BGR)
- Red Sea (SDN)
- Redonda (ATG)
- Region of Košice (SVK)
- Region of Trenčín (SVK)
- Region of Trnava (SVK)
- Region of Žilina (SVK)
- RegiÃ£o AutÃ³noma dos AÃ§ores (PRT)
- RegiÃ³n de Atacama (CHL)
- RegiÃ³n de AysÃ©n del Gral.IbaÃ±ez del Campo (CHL)
- RegiÃ³n de Coquimbo (CHL)
- RegiÃ³n de Los RÃ­os (CHL)
- RegiÃ³n del Libertador Bernardo O'Higgins (CHL)
- Rezina (MDA)
- Rheinland-Pfalz (DEU)
- Riau Islands (IDN)
- Rio Granda do Norte (BRA)
- Rio de Jeneiro (BRA)
- River Gee (LBR)
- Rivercess (LBR)
- Rivne Oblast (UKR)
- Rum Cay (BHS)
- Ruvuma (TZA)
- Ryanggang (PRK)
- Rēzeknes novads (LVA)
- Rīga (LVA)
- SETÃBAL (PRT)
- SIngerei (MDA)
- SUCEAVA (ROU)
- Sabah (MYS)
- Sabaragamuwa Province (LKA)
- Saga Prefecture (JPN)
- Saigang (MMR)
- Saint Andrew (BRB)
- Saint Andrew (GRD)
- Saint Andrew (DMA)
- Saint Barthélemy (BLM)
- Saint David (DMA)
- Saint Elizabeth (JAM)
- Saint George (DMA)
- Saint George (BRB)
- Saint George (VCT)
- Saint George (GRD)
- Saint George (ATG)
- Saint John (DMA)
- Saint Loui (SYC)
- Saint Luke (DMA)
- Saint Patrick (GRD)
- Saint Paul (ATG)
- Saint Paul's Bay (MLT)
- Saint Peter (ATG)
- Saint Peter Basseterre (KNA)
- Saint Thomas (JAM)
- Sal (CPV)
- Salavan (LAO)
- Saldus novads (LVA)
- Samangan (AFG)
- Samara Oblast (RUS)
- Samarqand Region (UZB)
- Samdrup Jongkhar (BTN)
- San Juan-Laventille (TTO)
- San Martín (PER)
- San Vicente (SLV)
- Sancti Spiritus (CUB)
- Sangre Grande (TTO)
- Sankuru (COD)
- Santa Bárbara (HND)
- Sao Paulo (BRA)
- Saramacca (SUR)
- Sarawak (MYS)
- Sarpang (BTN)
- Sassandra-Marahoue (CIV)
- Sava (MDG)
- Savanes (CIV)
- Schaffhausen (CHE)
- Schleswig-Holstein (DEU)
- Segou (MLI)
- Semnan (IRN)
- Seoul (KOR)
- Sfax (TUN)
- Shaanxi Province (CHN)
- Shan (MMR)
- Shinyanga (TZA)
- Siauliai County (LTU)
- Siem Reap (KHM)
- Siguldas novads (LVA)
- Siliana (TUN)
- Sindh (PAK)
- Sirdaryo Region (UZB)
- Sistan and Baluchestan (IRN)
- Sivas (TUR)
- Skåne län (SWE)
- Sliven (BGR)
- Smiltenes novads (LVA)
- Smolyan (BGR)
- Socotra (YEM)
- Sofia (BGR)
- Sofia City (BGR)
- Sohag Governorate (EGY)
- Somogy (HUN)
- Soroca (MDA)
- Sousse (TUN)
- South Abaco (BHS)
- South Khorasan (IRN)
- South Kordofan (SDN)
- South Ostrobothnia (FIN)
- South Sumatra (IDN)
- South-East District (BWA)
- Southern District (BWA)
- Southern Governorate (BHR)
- Southern Region (MWI)
- Stefan Voda (MDA)
- Suchitepéquez (GTM)
- Sud-Ouest (BFA)
- Sud-Ubangi (COD)
- Surxondaryo Region (UZB)
- Sverdlovsk Oblast (RUS)
- Syrmia District (SRB)
- São Tomé Province (STP)
- Södermanlands län (SWE)
- Sơn La (VNM)
- TULCEA (ROU)
- Ta'izz Governorate (YEM)
- Tabora (TZA)
- Tabuk Region (SAU)
- Tacuarembó (URY)
- Tadjourah (DJI)
- Tafilah (JOR)
- Taichung (TWN)
- Taitung County (TWN)
- Tajura' wa an Nawahi al Arba (LBY)
- Takamaka (SYC)
- Talsu novads (LVA)
- Tamakautoga (NIU)
- Tanitharyi (MMR)
- Taoyuan (TWN)
- Targovishte (BGR)
- Tashkent (UZB)
- Tashkent Region (UZB)
- Tataouine (TUN)
- Tbilisi (GEO)
- Tehran (IRN)
- Tekirdağ (TUR)
- Telsiai County (LTU)
- Temburong (BRN)
- Terengganu (MYS)
- Ternopil Oblast (UKR)
- Thaa (MDV)
- Thanh Hóa (VNM)
- Thessalia-Central Greece (GRC)
- Thimpu (BTN)
- Thừa Thiên Huế (VNM)
- Tianjin Municipality (CHN)
- Tipaza (DZA)
- Tiranë (ALB)
- Tirol (AUT)
- Tiền Giang (VNM)
- Tobago (TTO)
- Tocantins (BRA)
- Toi (NIU)
- Tokushima Prefecture (JPN)
- Tolna (HUN)
- Tombali (GNB)
- Tombouctou (MLI)
- Tongatapu (TON)
- Tottori Prefecture (JPN)
- Toyama (JPN)
- Tozeur (TUN)
- Trabzon (TUR)
- Trashiyangtse (BTN)
- Trelawny (JAM)
- Trinity Palmetto Point (KNA)
- Trà Vinh (VNM)
- Tukuma novads (LVA)
- Tunapuna-Piarco (TTO)
- Tunis (TUN)
- Turkana (KEN)
- Tutong (BRN)
- Tuyên Quang (VNM)
- Tây Ninh (VNM)
- Töv (MNG)
- Ucayali (PER)
- Udmurtia (RUS)
- Ujae (MHL)
- Ulaanbaatar (MNG)
- Umm Slal (QAT)
- Upper Nile (SSD)
- Uppsala län (SWE)
- Uruzgan (AFG)
- Utena County (LTU)
- Uthai Thani Province (THA)
- Uttarākhand (IND)
- Uusimaa (FIN)
- Uvs (MNG)
- VILA REAL (PRT)
- VISEU (PRT)
- Vaitupu (TUV)
- Vakinankaratra (MDG)
- Valkas novads (LVA)
- Valle Du Bandama (CIV)
- Varna (BGR)
- Vas (HUN)
- Vatovavy-Fitovinany (MDG)
- Vava'u (TON)
- Veliko Tarnovo (BGR)
- Vestfold og Telemark (NOR)
- Vidin (BGR)
- Viken (NOR)
- Viljandi maakond (EST)
- Villa Clara (CUB)
- Vilnius County (LTU)
- Vinnytsia Oblast (UKR)
- Vitebsk (BLR)
- Vlorë (ALB)
- Vologda Oblast (RUS)
- Vratsa (BGR)
- Vzhodna (SVN)
- Västerbottens län (SWE)
- Västernorrlands län (SWE)
- WEST REGION (SGP)
- Waikato Region (NZL)
- Wakayama Prefecture (JPN)
- Wangdue Phodrang (BTN)
- Wele-Nzas Province (GNQ)
- West Bank (PSE)
- West Kalimantan (IDN)
- West Kazakhstan Region (KAZ)
- West Sulawesi (IDN)
- West Sumatra (IDN)
- Western (ZMB)
- Western (FJI)
- Western Area (SLE)
- Western Bahr el Ghazal (SSD)
- Western Province (LKA)
- Western Province (RWA)
- Western Region (UGA)
- Wotho (MHL)
- Wyoming (USA)
- Xaignabouli (LAO)
- Xorazm Region (UZB)
- Yamaguchi (JPN)
- Yamanashi (JPN)
- Yangon (MMR)
- Yap (FSM)
- Yaren (NRU)
- Yazd (IRN)
- Yerevan (ARM)
- Yilan County (TWN)
- Yoro (HND)
- Zacapa (GTM)
- Zaghouan (TUN)
- Zahodna Slovenija (SVN)
- Zaire (AGO)
- Zanjan (IRN)
- Zanzan (CIV)
- Zaporizhia Oblast (UKR)
- Zavkhan (MNG)
- Zhejiang Province (CHN)
- Zinder/Diffa (NER)
- Zuid-Holland (NLD)
- Zürich (CHE)
- ÃVORA (PRT)
- ÑEEMBUCU (PRY)
- Örebro län (SWE)
- Östergötlands län (SWE)
- Điện Biên (VNM)
- Đắk Lắk (VNM)
- Đắk Nông (VNM)
- Đồng Nai (VNM)
- Đồng Tháp (VNM)
- Ħamrun (MLT)
- Żabbar (MLT)
- Żebbuġ Gozo (MLT)
- Żebbuġ Malta (MLT)

Commit: 85074c71 (data+report; this line records the data commit hash)

## Amendment #3 — follow-up 3 transport-failure recovery rerun (2026-12-12)

Run: `dossier-quality-rerate-adm1-20261130` (same frozen-partner protocol:
vs parent + 2 frozen siblings, seed at previous final, alpha
0.20/0.08/0.05). The follow-up-3 pass that died on the OpenRouter daily
guardrail left 4,794 transport-failure iterations (iterations
3253–8046, $0 cost, contiguous tail of pair-history). Those TF entries
were stripped from `pair-history.json` (backup
`pair-history.prefollowup3.json` in /tmp during the run; kept history =
3,252 iterations, ok 2,809 / rejected 443) and the stripped subset was
rerun under a fresh $10 session cap. The rerun stopped cleanly at the
cap: aggregate `stopped='MAX_USD_RERATE 10.00 (fresh cap) reached at
session spend 10.001755823668, cumulative 25.032514616576'`, created
2026-12-12T17:45:28Z.

Note on stale files: the run dir still contains 2,501 old
transport-failure `result-iter*.json` files numbered up to 8046 from
the dead followup-3 pass. They are NOT part of the adopted final set.
The adopted set is the aggregate's 5,545 iterations (1–5545
consecutive), verified below to contain zero transport failures.

### Counts

- Adopted final set (aggregate): **5,545 iterations — ok 4,802 /
  rejected 743 / transport_failure 0**.
- Recovery segment (iterations 3253–5545, the rerun TF subset):
  2,293 calls — ok 1,993 / rejected 300 / TF 0. (Rejected = parse
  failures, no update applied, per one-attempt protocol.)
- New finals synced vs follow-up 2: **544** (932 − 388 previously
  synced). Sync via `adm1_sync_finals.py`: synced=932 total
  (score = iterativeScore = rerate_final, band re-derived, provenance
  recorded), uncovered_partial=420, missing=0.
- Cumulative fully rerated: **932 / 1,352** written units.
- Still uncovered: **420** units (419 never reached + Tabuk Region
  partial 5/6 pairs) — full list below; machine record in
  `rerate_uncovered` in the ADM1 manifest.

### Cost

- Recovery session spend: **$10.0018** (fresh cap, within the
  ~$10.50 ceiling).
- Cumulative rerate total (aggregate `total_usd`): **$25.0325**
  (prior $15.0308 + recovery $10.0018).

### Build / tests / deploy

- `tools/build_data.py` → OK (233 countries, 3241 admin1 units;
  ranks, meta and `divisionSpread` re-derived).
- `tools.test_freeze_paths`, `tools.test_instruments`,
  `tools.test_pipeline_invariants` → 40 passed.
- Cache tokens: `v=20261130e` → `v=20261130f` (js/app.js ×2,
  index.html ×1).
- Credential gate: `/tmp/.openrouter_key` present, mode 600, zero key
  matches in js/app.js / index.html / data/admin1.json /
  data/countries.json.
- Auto-deployed (commit + push), per standing instruction.

### Still uncovered by name (420, previous final kept)

- 'Eua (TON)
- ALTO PARAGUAY (PRY)
- Acquaviva (SMR)
- Ad Dali' Governorate (YEM)
- Airai (PLW)
- Akita (JPN)
- Akmola Region (KAZ)
- Al Marqab (LBY)
- Almaty (KAZ)
- Altai Krai (RUS)
- Amoron'i Mania (MDG)
- An Nuqat al Khams (LBY)
- Analamanga (MDG)
- Anhui Province (CHN)
- Anse Aux P (SYC)
- Anse Etoil (SYC)
- Aqaba (JOR)
- Aragón (ESP)
- Arequipa (PER)
- Arkhangelsk Oblast (RUS)
- Asyut Governorate (EGY)
- Atsinanana (MDG)
- Auckland Region (NZL)
- Avatele (NIU)
- Awdal (SOM)
- Ayeyarwady (MMR)
- BOQUERON (PRY)
- BOTOSANI (ROU)
- BRAGANÃA (PRT)
- BUZAU (ROU)
- Badakhshan (AFG)
- Bago (MMR)
- Baja Verapaz (GTM)
- Balkh (AFG)
- Bar Municipality (MNE)
- Bas-Sassandra (CIV)
- Bauskas novads (LVA)
- Belize (BLZ)
- Bengo (AGO)
- Bern (CHE)
- Biminis (BHS)
- Bioko Norte (GNQ)
- Black Point (BHS)
- Blekinge län (SWE)
- Borgo Maggiore (SMR)
- Bormla (MLT)
- Bremen (DEU)
- Brokopondo (SUR)
- Burgenland (AUT)
- Busan (KOR)
- Bạc Liêu (VNM)
- CASTELO BRANCO (PRT)
- CENTRAL (PRY)
- CONCEPCION (PRY)
- CORDILLERA (PRY)
- Cairo Governorate (EGY)
- Calabarzon (PHL)
- Cantabria (ESP)
- Cao Bằng (VNM)
- Capital Governorate (BHR)
- Casablanca-Settat (MAR)
- Cat Island (BHS)
- Central (FJI)
- Central District (BWA)
- Central Java (IDN)
- Central Luzon (PHL)
- Central Region (GHA)
- Central Region (MWI)
- Centre-Ouest (BFA)
- Centre-Sud (BFA)
- Cetinje Municipality (MNE)
- Chaguanas (TTO)
- Chaharmahal and Bakhtiari (IRN)
- Charlotte (VCT)
- Chelyabinsk Oblast (RUS)
- Chiesanuova (SMR)
- Chinandega (NIC)
- Choiseul (LCA)
- Christ Church (BRB)
- Chuy Region (KGZ)
- Cienfuegos (CUB)
- Città di San Marino (SMR)
- Comarca Ngäbe-Buglé (PAN)
- Conakry (GIN)
- Connacht (IRL)
- Copperbelt (ZMB)
- Crete (GRC)
- Cross River (NGA)
- Cuyuni-Mazaruni (GUY)
- DAMBOVITA (ROU)
- Davao Region (PHL)
- Daykundi (AFG)
- Dennery (LCA)
- Dhaka (BGD)
- Dili (TLS)
- Dingli (MLT)
- District Autonome De Yamoussoukro (CIV)
- District of Prizren (XKX)
- Districts of Republican Subordination (TJK)
- Dobeles novads (LVA)
- Dodoma (TZA)
- East Berbice-Corentyne (GUY)
- East Grand Bahama (BHS)
- East Java (IDN)
- East Nusa Tenggara (IDN)
- Eastern Province (RWA)
- Edirne (TUR)
- Erbil (IRQ)
- Exuma (BHS)
- Fars (IRN)
- Fejér (HUN)
- Fiorentino (SMR)
- Flevoland (NLD)
- Fryslân (NLD)
- Fukushima (JPN)
- GALATI (ROU)
- GORJ (ROU)
- GUARDA (PRT)
- Gabrovo (BGR)
- Gafsa (TUN)
- Gaza (MOZ)
- Genève (CHE)
- Ghadamis (LBY)
- Ghajnsielem (MLT)
- Giza Governorate (EGY)
- Glacis (SYC)
- Gomel (BLR)
- Gotlands län (SWE)
- Grand Anse (SYC)
- Graubünden (CHE)
- Guadeloupe (GLP)
- Guaviare (COL)
- Gyeonggi (KOR)
- Haa Alif (MDV)
- Hadhramaut (YEM)
- Hainan Province (CHN)
- Hakkâri (TUR)
- Hallands län (SWE)
- Haut-Katanga (COD)
- Hauts-Bassins (BFA)
- Havana (CUB)
- Heilongjiang Province (CHN)
- Homa Bay (KEN)
- Hormozgan (IRN)
- Hualien County (TWN)
- Huambo (AGO)
- Hunan Province (CHN)
- Hà Nội	 (VNM)
- Hưng Yên (VNM)
- Ihorombe (MDG)
- Inner Mongolia Autonomous Region (CHN)
- Irbid (JOR)
- Iringa (TZA)
- Isabel (SLB)
- Isfahan (IRN)
- Ishikawa Prefecture (JPN)
- Itasy (MDG)
- Ivano-Frankivsk Oblast (UKR)
- Iwate (JPN)
- Jelgavas novads (LVA)
- Jendouba (TUN)
- Jewish Autonomous Oblast (RUS)
- Jhārkhand (IND)
- Jiangxi Province (CHN)
- Jihomoravský kraj (CZE)
- Jowzjan (AFG)
- Jēkabpils novads (LVA)
- Kakheti (GEO)
- Kalmar län (SWE)
- Kamchatka Krai (RUS)
- Kampot (KHM)
- Kapisa (AFG)
- Karaganda Region (KAZ)
- Karlovarský kraj (CZE)
- Kasserine (TUN)
- Kaunas County (LTU)
- Keelung (TWN)
- Kerman (IRN)
- Kermanshah (IRN)
- Keserwan-Jbeil (LBN)
- Khammouane (LAO)
- Kharkiv Oblast (UKR)
- Khmelnytskyi Oblast (UKR)
- Khuzestan (IRN)
- Kilimanjaro (TZA)
- Kinshasa (COD)
- Kirkop (MLT)
- Kié-Ntem Province (GNQ)
- Kochi Prefecture (JPN)
- Kogi (NGA)
- Kohgiluyeh and Boyer-Ahmad (IRN)
- Krasnodar Krai (RUS)
- Kronobergs län (SWE)
- Kuala Lumpur (MYS)
- Kuldīgas novads (LVA)
- Kumamoto (JPN)
- Kyiv (UKR)
- Kyoto Prefecture (JPN)
- LEIRIA (PRT)
- La RiviÃ¨re (SYC)
- Lacs (CIV)
- Laikipia (KEN)
- Lattakia (SYR)
- Leribe District (LSO)
- Lika-Senj (HRV)
- Littoral (BEN)
- Long An (VNM)
- Lviv Oblast (UKR)
- Līvānu novads (LVA)
- Lạng Sơn (VNM)
- Ma'an (JOR)
- Madonas novads (LVA)
- Magway (MMR)
- Mahaica-Berbice (GUY)
- Makira (SLB)
- Maldonado (URY)
- Malé (MDV)
- Manchester (JAM)
- Mandalay (MMR)
- Maputo (MOZ)
- Mari El (RUS)
- Markazi (IRN)
- Marrakech-Safi (MAR)
- Marsabit (KEN)
- Mashonaland Central (ZWE)
- Mashonaland East (ZWE)
- Matanzas (CUB)
- Meemu (MDV)
- Miyazaki Prefecture (JPN)
- Mojkovac Municipality (MNE)
- Mon (MMR)
- Morogoro (TZA)
- Moscow Oblast (RUS)
- Mqabba (MLT)
- Munster (IRL)
- Murmansk Oblast (RUS)
- Muscat (OMN)
- Médenine (TUN)
- Mārupes novads (LVA)
- Mġarr (MLT)
- Nabeul (TUN)
- Nagano (JPN)
- Namukulu (NIU)
- Nara Prefecture (JPN)
- Naxxar (MLT)
- Negeri Sembilan (MYS)
- Nevşehir (TUR)
- New Providence (BHS)
- Ngounié (GAB)
- Nibok (NRU)
- Ninh Bình (VNM)
- North Carolina (USA)
- North Gyeongsang (KOR)
- North Kalimantan (IDN)
- North Khorasan (IRN)
- North Pemba (TZA)
- North Sumatra (IDN)
- North-West District (BWA)
- Northern Ireland (GBR)
- Northern Province (RWA)
- Northern Region (MWI)
- Nyanga (GAB)
- Nyeri (KEN)
- Obwalden (CHE)
- Ogooué-Maritime (GAB)
- Ogres novads (LVA)
- Okayama Prefecture (JPN)
- Orellana (ECU)
- Otago Region (NZL)
- Outer Isla (SYC)
- Paola (MLT)
- Paramaribo (SUR)
- Paro (BTN)
- Parwan (AFG)
- Penza Oblast (RUS)
- Perm Krai (RUS)
- Phnom Penh (KHM)
- Phoenix Islands (KIR)
- Phú Thọ (VNM)
- Phú Yên (VNM)
- Plateaux (COG)
- Poltava Oblast (UKR)
- Port Glaud (SYC)
- Port Louis (MUS)
- Potaro-Siparuni (GUY)
- Provincia de Herrera (PAN)
- Pskov Oblast (RUS)
- Puebla (MEX)
- Putrajaya (MYS)
- Qala (MLT)
- Qormi (MLT)
- Quiché (GTM)
- Quảng Bình (VNM)
- RIscani (MDA)
- Rabat-Salé-Kenitra (MAR)
- Ragged Island (BHS)
- Red Sea (SDN)
- Redonda (ATG)
- RegiÃ£o AutÃ³noma dos AÃ§ores (PRT)
- RegiÃ³n de AysÃ©n del Gral.IbaÃ±ez del Campo (CHL)
- RegiÃ³n de Los RÃ­os (CHL)
- RegiÃ³n del Libertador Bernardo O'Higgins (CHL)
- Riau Islands (IDN)
- Rio Granda do Norte (BRA)
- Rio de Jeneiro (BRA)
- Rum Cay (BHS)
- Ruvuma (TZA)
- Sabah (MYS)
- Saigang (MMR)
- Saint Andrew (DMA)
- Saint Barthélemy (BLM)
- Saint David (DMA)
- Saint George (VCT)
- Saint George (GRD)
- Saint George (ATG)
- Saint John (DMA)
- Saint Loui (SYC)
- Saint Luke (DMA)
- Saint Paul (ATG)
- Saint Peter (ATG)
- Samangan (AFG)
- Samara Oblast (RUS)
- San Vicente (SLV)
- Sancti Spiritus (CUB)
- Sankuru (COD)
- Santa Bárbara (HND)
- Sao Paulo (BRA)
- Sarawak (MYS)
- Semnan (IRN)
- Seoul (KOR)
- Shaanxi Province (CHN)
- Siguldas novads (LVA)
- Siliana (TUN)
- Sirdaryo Region (UZB)
- Sivas (TUR)
- Skåne län (SWE)
- Smiltenes novads (LVA)
- Smolyan (BGR)
- Socotra (YEM)
- Sofia (BGR)
- Sofia City (BGR)
- Sohag Governorate (EGY)
- Somogy (HUN)
- Sousse (TUN)
- South Abaco (BHS)
- South Khorasan (IRN)
- South-East District (BWA)
- Southern Region (MWI)
- Sud-Ubangi (COD)
- São Tomé Province (STP)
- Södermanlands län (SWE)
- Sơn La (VNM)
- Tabuk Region (SAU)
- Takamaka (SYC)
- Tanitharyi (MMR)
- Targovishte (BGR)
- Tashkent (UZB)
- Tashkent Region (UZB)
- Tbilisi (GEO)
- Telsiai County (LTU)
- Ternopil Oblast (UKR)
- Thaa (MDV)
- Thanh Hóa (VNM)
- Thimpu (BTN)
- Thừa Thiên Huế (VNM)
- Tianjin Municipality (CHN)
- Tirol (AUT)
- Tokushima Prefecture (JPN)
- Tolna (HUN)
- Tombali (GNB)
- Toyama (JPN)
- Tozeur (TUN)
- Trabzon (TUR)
- Tuyên Quang (VNM)
- Udmurtia (RUS)
- Ulaanbaatar (MNG)
- Umm Slal (QAT)
- Uppsala län (SWE)
- Uthai Thani Province (THA)
- Uttarākhand (IND)
- Uvs (MNG)
- VILA REAL (PRT)
- VISEU (PRT)
- Valkas novads (LVA)
- Varna (BGR)
- Vatovavy-Fitovinany (MDG)
- Vava'u (TON)
- Veliko Tarnovo (BGR)
- Vidin (BGR)
- Viken (NOR)
- Villa Clara (CUB)
- Vinnytsia Oblast (UKR)
- Vitebsk (BLR)
- Vologda Oblast (RUS)
- WEST REGION (SGP)
- West Bank (PSE)
- West Kalimantan (IDN)
- West Sulawesi (IDN)
- Western (FJI)
- Western Province (RWA)
- Wyoming (USA)
- Yamanashi (JPN)
- Yangon (MMR)
- Yerevan (ARM)
- Yoro (HND)
- Zaghouan (TUN)
- Zahodna Slovenija (SVN)
- Zanjan (IRN)
- Zinder/Diffa (NER)
- Zürich (CHE)
- ÃVORA (PRT)
- ÑEEMBUCU (PRY)
- Örebro län (SWE)
- Östergötlands län (SWE)
- Đắk Lắk (VNM)
- Đắk Nông (VNM)
- Ħamrun (MLT)
- Żabbar (MLT)
- Żebbuġ Gozo (MLT)
- Żebbuġ Malta (MLT)

Commit: be3c4d6a (data+report; this line records the data commit hash)

## Amendment #4 — follow-up 4 fresh-cap rerate completion (2026-12-14)

Run: `dossier-quality-rerate-adm1-20261130` (same frozen-partner
protocol: vs parent + 2 frozen siblings, seed at previous final,
alpha 0.20/0.08/0.05). Follow-up 4 (pid 820796,
`python3 -u dossier_quality_rerate.py adm1`, resuming at iteration
5546 of 8,046 scheduled with 2,501 remaining) was adopted across
multiple handoffs and stopped cleanly at its fresh $10 session cap:
aggregate `stopped='MAX_USD_RERATE 10.00 (fresh cap) reached at
session spend 10.000709133970, cumulative 35.033223750546'`,
created 2026-12-14T00:40:53Z. The aggregate was rewritten on exit
(prior mtime was the followup3 stop, 2026-12-12T17:45:28Z).

Note on stale files: the run dir still contains 2,501 old
transport-failure `result-iter*.json` files from the dead Dec-8 pass
numbered up to 8046. They are NOT part of the adopted final set. The
adopted set is the aggregate's 7,626 iterations (1–7626 consecutive),
verified below to contain zero transport failures.

### Counts

- Adopted final set (aggregate): **7,626 iterations — ok 6,562 /
  rejected 1,064 / transport_failure 0**.
- Follow-up 4 segment (iterations 5546–7626): **2,081 calls — ok
  1,760 / rejected 321 / TF 0** (420 of the 2,501 scheduled
  followup4 iterations unrun at cap). (Rejected = parse failures,
  no update applied, per one-attempt protocol.)
- New finals synced vs follow-up 3: **349** (1,281 − 932 previously
  synced; no previously-synced final changed). Sync via
  `adm1_sync_finals.py`: synced=1281 total
  (score = iterativeScore = rerate_final, band re-derived,
  provenance recorded), uncovered_partial=71, missing=0.
- Cumulative fully rerated: **1,281 / 1,352** written units.
- Still uncovered: **71** units — full list below; machine record in
  `rerate_uncovered` in the ADM1 manifest.

### Cost

- Follow-up 4 session spend: **$10.0007** (fresh cap).
- Cumulative rerate total (aggregate `total_usd`): **$35.0332**
  (prior $25.0325 + followup4 $10.0007).

### Build / tests / deploy

- `tools/build_data.py` → OK (233 countries, 3241 admin1 units;
  ranks, meta and `divisionSpread` re-derived).
- `tools.test_freeze_paths`, `tools.test_instruments`,
  `tools.test_pipeline_invariants` → 40 passed.
- Cache tokens: `v=20261130f` → `v=20261130g` (js/app.js ×2,
  index.html ×1).
- Credential gate: `/tmp/.openrouter_key` present; zero key matches
  in the committed diff / js/app.js / index.html /
  data/admin1.json / aggregate.
- Auto-deployed (commit + push), per standing instruction.

### Still uncovered by name (71, previous final kept)

- Al Marqab (LBY)
- 'Eua (TON)
- Tozeur (TUN)
- Putrajaya (MYS)
- Kuala Lumpur (MYS)
- Hormozgan (IRN)
- Socotra (YEM)
- Mandalay (MMR)
- Mon (MMR)
- Ayeyarwady (MMR)
- Chaguanas (TTO)
- GUARDA (PRT)
- VILA REAL (PRT)
- Região AutÃ³noma dos AÃ§ores (PRT)
- Sivas (TUR)
- Hakkâri (TUR)
- Ihorombe (MDG)
- Itasy (MDG)
- Fiorentino (SMR)
- Chiesanuova (SMR)
- Arkhangelsk Oblast (RUS)
- Vologda Oblast (RUS)
- Kinshasa (COD)
- Muscat (OMN)
- DAMBOVITA (ROU)
- GORJ (ROU)
- Central Luzon (PHL)
- North Pemba (TZA)
- Kampot (KHM)
- Chuy Region (KGZ)
- Anse Aux P (SYC)
- Takamaka (SYC)
- Anse Etoil (SYC)
- Shaanxi Province (CHN)
- Anhui Province (CHN)
- Tokushima Prefecture (JPN)
- Sirdaryo Region (UZB)
- Meemu (MDV)
- Bioko Norte (GNQ)
- Cat Island (BHS)
- Havana (CUB)
- Dennery (LCA)
- Thanh Hóa (VNM)
- Hưng Yên (VNM)
- Sơn La (VNM)
- Thừa Thiên Huế (VNM)
- ALTO PARAGUAY (PRY)
- West Kalimantan (IDN)
- East Nusa Tenggara (IDN)
- Thimpu (BTN)
- Keserwan-Jbeil (LBN)
- Gyeonggi (KOR)
- Smiltenes novads (LVA)
- Valkas novads (LVA)
- Madonas novads (LVA)
- Ogres novads (LVA)
- Saint Paul (ATG)
- Orellana (ECU)
- Central Region (MWI)
- Provincia de Herrera (PAN)
- Ghajnsielem (MLT)
- Żebbuġ Gozo (MLT)
- Lattakia (SYR)
- Red Sea (SDN)
- Mashonaland Central (ZWE)
- Keelung (TWN)
- Hualien County (TWN)
- Northern Province (RWA)
- Phoenix Islands (KIR)
- Nyanga (GAB)
- Guadeloupe (GLP)

Commit: 283549b5 (data+report; this line records the data commit hash)

## Amendment #5 — follow-up 5 final-71 completion (2026-12-14)

Run: `dossier-quality-rerate-adm1-20261130` (same frozen-partner
protocol: vs parent + 2 frozen siblings, seed at previous final,
alpha 0.20/0.08/0.05). Follow-up 5 (pid 3313629,
`python3 -u dossier_quality_rerate.py adm1`, resuming at iteration
7627 of 8,046 scheduled with 420 remaining) completed ALL remaining
iterations cleanly (aggregate created 2026-12-14T08:15:33Z,
`stopped=None`). Scheduling verified before launch: frozen-presync
seeds/partners; remaining triples = exactly the 71 uncovered units
(no re-rating of synced units).

Transport failures: 4 TFs appeared during followup5 ('Eua vs Niuas
rep1 iter 7693; Fiorentino vs SMR:country rep1 iter 7793;
Chiesanuova vs SMR:country rep2 iter 7808; Orellana vs ECU:country
rep1 iter 7811 — all costless, no update). Per protocol they were
stripped (only those iterations; backup
`pair-history.followup5-prestrip.json`, prestrip aggregate backup in
analysis/) and rerun once in a fresh capped invocation (pid 2354695,
iterations 8043–8046, all ok). No TFs in the rerun.

### Counts

- Adopted final set (aggregate): **8,046 iterations — ok 6,927 /
  rejected 1,119 / transport_failure 0**.
- Follow-up 5 segment (420 iterations incl. 4 TF-subset reruns):
  **ok 365 / rejected 55 / TF 0**. (Rejected = parse failures,
  no update applied, per one-attempt protocol.)
- New finals synced vs follow-up 4: **71** (1,352 − 1,281 previously
  synced; no previously-synced final changed). Sync via
  `adm1_sync_finals.py`: synced=1352 total
  (score = iterativeScore = rerate_final, band re-derived,
  provenance recorded), uncovered_partial=0, missing=0.
- Cumulative fully rerated: **1,352 / 1,352** written units.
- Still uncovered: **none** (`rerate_uncovered` = []).

### Cost

- Follow-up 5 session spend: **$1.9891** (420 call costs incl.
  TF-subset reruns; well under the fresh $10 cap).
- Cumulative rerate total (aggregate `total_usd`): **$37.0223**
  (prior $35.0332 + followup5 $1.9891).

### Build / tests / deploy

- `tools/build_data.py` → OK (233 countries, 3241 admin1 units;
  ranks, meta and `divisionSpread` re-derived).
- `tools.test_freeze_paths`, `tools.test_instruments`,
  `tools.test_pipeline_invariants` → 40 passed.
- Cache tokens: `v=20261130g` → `v=20261130h` (js/app.js ×2,
  index.html ×1).
- Credential gate: `/tmp/.openrouter_key` present; zero key matches
  in js/app.js / index.html / data/admin1.json / data/countries.json /
  aggregate / manifest / committed diff.
- Auto-deployed (commit + push), per standing instruction.

### Still uncovered by name

None.

Commit: 84dfda19 (data+report; this line records the data commit hash)

## CASCADE-2 amendment — ADM1 scope (2026-12-16, cap-stopped partial deploy)

Second cascade pass (fixed identity gate, commit 3e875a14) over the
1,202 ADM1 units uncovered by the 20261130 cascade (1,163 rejected +
39 gap_no_json), via `CASCADE2=1 dossier_quality_cascade.py adm1`
(pid 20064, own run dir/manifest
`dossier-quality-cascade-adm1-cascade2-20261130` /
`dossier-quality-manifest-adm1-cascade2.json`); the 1,352 previously
written units were not reprocessed. Fresh cascade cap $10 (script
CASCADE2_MAX_USD) was not approached.

### Cascade

- Attempted 1,202 — written 792, rejected 397, gap_no_json 13.
- Session/cumulative cascade spend: $2.1736 (`cascade2_total_usd`
  2.1735891616, `cascade2_stopped=None`).
- GAP rejected subset — all were in the uncovered scope and all five
  were newly written: Andhra Pradesh (written; rerate partial, below),
  North Ossetia–Alania (written + fully rerated), Gaziantep (written +
  fully rerated), Isparta (written + fully rerated), New Hampshire
  (written + fully rerated).

### Leak preflight / repair (newly written)

- Rendered-dossier gate (chrome-stripped `find_identity_leaks` +
  `assert_user_text_clean`) on all 792 written: 787 clean, 5 failing
  on user_text_not_clean score-bearing numerics only (Maryland,
  Colorado, Louisiana, California, Demerara-Mahaica; no identity leaks).
- Repair via existing reblind lane (`leak_repair_reblind.rewrite_field`,
  mimo, one attempt per affected blind field; backup
  `analysis/leak_repair_adm1_cascade2_backup.json`): all 5 repaired and
  re-verified clean (0 leaks). Cost $0.0031. Scores untouched.

### Rerate

- `RERATE2=1 dossier_quality_rerate.py adm1` (pid 4098468, own run
  dir/aggregate `dossier_quality_rerate_adm1_cascade2.json`, frozen
  pre-sync seeds/partners, fresh $10 cap): cap-stopped cleanly at
  2,135 iterations (1–2135 sequential) of 4,742 scheduled —
  ok 1,867 / rejected 268 / transport_failure 0 (TF=0 verified in the
  adopted aggregate; no strip/rerun needed).
- Session spend $10.0014 (`total_usd` 10.0014432065; stopped=
  MAX_USD_RERATE fresh cap). Per-unit: 792 scheduled, 356 fully
  rerated, 436 partial/uncovered at cap.

### Sync / cumulative

- Synced: 356 new ADM1 finals to data/admin1.json (score =
  iterativeScore = rerate_final, band re-derived, provenance
  recorded). Partial/cap-uncovered units keep previous finals.
- Cumulative fully rerated ADM1: 1,352 previously written +
  356 cascade-2 = 1,708 of 3,241 ADM1 units (in the cascade lineage:
  1,708 of 2,554 flagged; 846 of the 1,202 cascade-2 scope remain
  uncovered — 410 cascade rejected/gap + 436 rerate-partial, named below).
- Country scope was deployed earlier (c7631f11): 12 new finals;
  country cumulative fully rerated 137 of 233 (cascade-uncovered
  remainder 14 named in all-countries-rerun-report.md).

### Cost (ADM1 scope this pass)

- Cascade $2.1736 + leak repair $0.0031 + rerate $10.0014 = $12.1781
  (cascade under its fresh $10 cap; rerate at its fresh $10 cap).

### Build / tests / deploy

- tools/build_data.py → OK (233 countries, 3241 admin1 units).
- Standard suite: 40 passed. test_harness.py: 83 passed (553 s).
- Cache: v=20261130j → v=20261130k (js/app.js, index.html).
- Credential gate on staged diff and auto-deploy: see commit log.

### Still uncovered by name — cascade rejected/gap (410)

- Nimruz (AFG) [12653393B2934199951965] — cascade rejected
- Nuristan (AFG) [12653393B50755551382850] — cascade rejected
- Panjshir (AFG) [12653393B47875238778335] — cascade rejected
- Korçë (ALB) [10019604B11091570243697] — cascade rejected
- Ras al-Khaimah (ARE) [86790563B13183784590468] — cascade rejected
- Shirak (ARM) [6114869B14983463018500] — cascade rejected
- Saint John (ATG) [74100532B54588500691901] — cascade rejected
- Saint Mary (ATG) [74100532B19516932260818] — cascade rejected
- Saint Philip (ATG) [74100532B52002127383103] — cascade rejected
- Queensland (AUS) [82085004B13995298844162] — cascade rejected
- Western Australia (AUS) [82085004B93533858076668] — cascade rejected
- Contiguous Azerbaijan (AZE) [63332228B70486487350611] — cascade rejected
- Cankuzo (BDI) [87207978B60812330206497] — cascade rejected
- Cibitoke (BDI) [87207978B68487327478732] — cascade rejected
- Muramvya (BDI) [87207978B78895752231307] — cascade rejected
- Muyinga (BDI) [87207978B26491438187770] — cascade rejected
- Mwaro (BDI) [87207978B17615748265547] — cascade rejected
- Ngozi (BDI) [87207978B61642532121810] — cascade rejected
- Rutana (BDI) [87207978B60452886876050] — cascade rejected
- Zou (BEN) [11314189B15837635829289] — cascade rejected
- Centre (BFA) [92566538B14190085014946] — cascade rejected
- Centre-Nord (BFA) [92566538B59117792838125] — cascade rejected
- Khulna (BGD) [32408957B3859287816056] — cascade rejected
- Rangpur (BGD) [32408957B77489436868882] — cascade rejected
- Blagoevgrad (BGR) [22928101B16069235588997] — cascade rejected
- Haskovo (BGR) [22928101B79406413645892] — cascade rejected
- Acklins (BHS) [57655419B62229097939124] — cascade rejected
- City of Freeport (BHS) [57655419B78426284582077] — cascade rejected
- Crooked Island (BHS) [57655419B45053914770402] — cascade rejected
- Inagua (BHS) [57655419B81962321006014] — cascade rejected
- Long Island (BHS) [57655419B2318826838910] — cascade gap_no_json
- Mangrove Cay (BHS) [57655419B49483307836090] — cascade rejected
- Mayaguana (BHS) [57655419B31239819863643] — cascade rejected
- North Eleuthera (BHS) [57655419B2538538242492] — cascade rejected
- San Salvador (BHS) [57655419B6447054147513] — cascade rejected
- South Eleuthera (BHS) [57655419B57652232258076] — cascade rejected
- West Grand Bahama (BHS) [57655419B65085412826087] — cascade rejected
- Cayo (BLZ) [66346737B25506523624111] — cascade rejected
- Stann Creek (BLZ) [66346737B48775360277934] — cascade rejected
- Mato Grosso do Sul (BRA) [14911670B40722526455680] — cascade rejected
- Rio Grande do Sul (BRA) [14911670B68448774564157] — cascade rejected
- Santa Catarina (BRA) [14911670B90188072957077] — cascade rejected
- Saint James (BRB) [18249212B3001356606985] — cascade rejected
- Saint Joseph (BRB) [18249212B83249722744294] — cascade rejected
- Saint Peter (BRB) [18249212B80874946619424] — cascade rejected
- Saint Philip (BRB) [18249212B1074587975674] — cascade rejected
- Saint Thomas (BRB) [18249212B6474479975640] — cascade rejected
- Belait (BRN) [89281809B69825435871977] — cascade rejected
- Trongsa (BTN) [66845921B42953625422300] — cascade rejected
- Lobaye (CAF) [63714938B21760912511834] — cascade rejected
- Vakaga (CAF) [63714938B35477763827744] — cascade rejected
- Newfoundland and Labrador (CAN) [82249235B96958463903898] — cascade rejected
- Nova Scotia (CAN) [82249235B69645938038492] — cascade rejected
- Ontario (CAN) [82249235B66370767641120] — cascade rejected
- Saskatchewan (CAN) [82249235B71336988791422] — cascade rejected
- Neuchâtel (CHE) [70761945B64873726514121] — cascade rejected
- Solothurn (CHE) [70761945B36749553910786] — cascade rejected
- Thurgau (CHE) [70761945B73326014959541] — cascade rejected
- Zug (CHE) [70761945B70106229378933] — cascade rejected
- Beijing Municipality (CHN) [43563684B17418114845297] — cascade rejected
- Chongqing Municipality (CHN) [43563684B97743196909507] — cascade rejected
- Henan Province (CHN) [43563684B96917371447908] — cascade rejected
- Macau Special Administrative Region (CHN) [43563684B97104103456250] — cascade rejected
- Qinghai Province (CHN) [43563684B46172434476792] — cascade rejected
- Shandong Province (CHN) [43563684B58995436924100] — cascade rejected
- Shanghai Municipality (CHN) [43563684B32591653033375] — cascade rejected
- Taiwan Province (CHN) [43563684B32372453033755] — cascade rejected
- Far North (CMR) [27767025B65184844379073] — cascade rejected
- Littoral (CMR) [27767025B72594666306589] — cascade rejected
- North (CMR) [27767025B7666404469333] — cascade rejected
- South (CMR) [27767025B67924123829422] — cascade rejected
- Ituri (COD) [28894549B71118016098951] — cascade rejected
- Lomami (COD) [28894549B21546057795066] — cascade rejected
- Lower Uele (COD) [28894549B47695765788779] — cascade rejected
- North Kivu (COD) [28894549B19306184040235] — cascade rejected
- Tshuapa (COD) [28894549B79800095019512] — cascade rejected
- Cuvette (COG) [67827341B35635210457277] — cascade rejected
- Niari (COG) [67827341B58284401685335] — cascade rejected
- Boa Vista (CPV) [35879248B70460974689380] — cascade rejected
- Brava (CPV) [35879248B86099575470036] — cascade rejected
- Mosteiros (CPV) [35879248B60508126620075] — cascade rejected
- Ribeira Brava (CPV) [35879248B49995424745322] — cascade rejected
- São Lourenço dos Órgãos (CPV) [35879248B32254847060203] — cascade rejected
- São Salvador do Mundo (CPV) [35879248B8506465148242] — cascade rejected
- Provincia Heredia (CRI) [80129987B30917059240714] — cascade rejected
- Provincia Puntarenas (CRI) [80129987B82779638600484] — cascade rejected
- Larnaca (CYP) [96831152B734989497708] — cascade rejected
- Královéhradecký kraj (CZE) [73172107B56271871797203] — cascade rejected
- Olomoucký kraj (CZE) [73172107B12746720248776] — cascade rejected
- Obock (DJI) [25444519B8926294731251] — cascade rejected
- Saint Joseph (DMA) [96108325B74916276227315] — cascade rejected
- Nordjylland (DNK) [84455774B84842167963849] — cascade rejected
- Syddanmark (DNK) [84455774B68755790009873] — cascade rejected
- Bahoruco (DOM) [93820187B31673622475180] — cascade rejected
- Barahona (DOM) [93820187B41996677752574] — cascade rejected
- Hato Mayor (DOM) [93820187B87609756624505] — cascade rejected
- Hermanas (DOM) [93820187B43347843561572] — cascade rejected
- La Altagracia (DOM) [93820187B39859379805868] — cascade rejected
- La Estrelleta (DOM) [93820187B70498401931302] — cascade rejected
- María Trinidad Sánchez (DOM) [93820187B48662055256445] — cascade rejected
- San Cristóbal (DOM) [93820187B84794649626527] — cascade rejected
- San Juan (DOM) [93820187B64803831351041] — cascade rejected
- Santiago (DOM) [93820187B32752500382745] — cascade rejected
- Santiago Rodríguez (DOM) [93820187B63902544885096] — cascade rejected
- Santo Domingo (DOM) [93820187B48877163432622] — cascade rejected
- Valverde (DOM) [93820187B40154216120461] — cascade rejected
- Naâma (DZA) [43142294B58874984978475] — cascade rejected
- Tizi Ouzou (DZA) [43142294B98309179755088] — cascade rejected
- Azuay (ECU) [780006B24339224838979] — cascade rejected
- Cotopaxi (ECU) [780006B34708550650195] — cascade rejected
- Esmeraldas (ECU) [780006B31400562589266] — cascade rejected
- Galápagos (ECU) [780006B54205469685650] — cascade rejected
- Imbabura (ECU) [780006B18414364413556] — cascade rejected
- Napo (ECU) [780006B95371609522575] — cascade rejected
- Pichincha (ECU) [780006B44300629339188] — cascade rejected
- Santa Elena (ECU) [780006B15798287521285] — cascade rejected
- Kafr el-Sheikh Governorate (EGY) [46179711B94393740490008] — cascade rejected
- Qena Governorate (EGY) [46179711B60822011452178] — cascade rejected
- Lääne-Viru maakond (EST) [21999144B8345617572164] — cascade rejected
- Pärnu maakond (EST) [21999144B29728943841955] — cascade rejected
- Võru maakond (EST) [21999144B65356680713058] — cascade rejected
- Dire Dawa (ETH) [75662566B22109266514860] — cascade gap_no_json
- Kainuu (FIN) [49019192B44835655910893] — cascade rejected
- North Karelia (FIN) [49019192B73736336897537] — cascade rejected
- Satakunta (FIN) [49019192B88711432523249] — cascade rejected
- Tavastia Proper (FIN) [49019192B65986062820565] — cascade rejected
- Bourgogne-Franche-Comté (FRA) [19338628B30439183828151] — cascade rejected
- Hauts-de-France (FRA) [19338628B36302232233914] — cascade rejected
- Île-de-France (FRA) [19338628B22645672383103] — cascade rejected
- Ogooué-Ivindo	 (GAB) [98808126B66499753932145] — cascade rejected
- England (GBR) [14339913B95766344400054] — cascade rejected
- Shida Kartli (GEO) [13066534B94010522959464] — cascade rejected
- Savannah Region (GHA) [69750345B26994269439887] — cascade rejected
- Kuntaur (GMB) [31243875B86283726287100] — cascade rejected
- Saint David (GRD) [93511190B20758743929628] — cascade rejected
- Avannaata (GRL) [42512837B56880650870693] — cascade rejected
- Northeast Greenland National Park (GRL) [42512837B15316814347491] — cascade rejected
- Qeqqata (GRL) [42512837B89373787162082] — cascade rejected
- Chimaltenango (GTM) [53557124B66453733615856] — cascade rejected
- Quetzaltenango (GTM) [53557124B53470403358651] — cascade rejected
- San Marcos (GTM) [53557124B78398693011322] — cascade rejected
- Totonicapán (GTM) [53557124B40850127361414] — cascade rejected
- Essequibo Islands-West Demerara (GUY) [73500413B61038187736836] — cascade rejected
- Colón (HND) [10453824B27729717308702] — cascade rejected
- Copán (HND) [10453824B73363653217090] — cascade rejected
- La Paz (HND) [10453824B11843061934635] — cascade rejected
- Varaždin (HRV) [27960609B77748153160451] — cascade rejected
- Vukovar-Syrmia (HRV) [27960609B91393345169260] — cascade rejected
- Sud Department (HTI) [49955354B58932724679351] — cascade rejected
- Baranya (HUN) [22733592B86637050333024] — cascade rejected
- Bács-Kiskun (HUN) [22733592B34864686161966] — cascade rejected
- Békés (HUN) [22733592B23182986205710] — cascade rejected
- Hajdú-Bihar (HUN) [22733592B65065142275382] — cascade rejected
- Komárom-Esztergom (HUN) [22733592B67277482146773] — cascade rejected
- Veszprém (HUN) [22733592B83106366455538] — cascade rejected
- Zala (HUN) [22733592B73257172814754] — cascade rejected
- Jammu and Kashmīr (IND) [1811400B42025667129192] — cascade rejected
- Gilan (IRN) [17685810B84447356108506] — cascade rejected
- Razavi Khorasan (IRN) [17685810B98247647047819] — cascade rejected
- Saint Mary (JAM) [11528761B1553841374990] — cascade rejected
- Fukuoka Prefecture (JPN) [47310658B84955483384411] — cascade rejected
- Hyogo Prefecture (JPN) [47310658B99690886618857] — cascade rejected
- Saitama (JPN) [47310658B92659408322453] — cascade rejected
- Shiga (JPN) [47310658B66619598690773] — cascade rejected
- Pavlodar Region (KAZ) [16772668B56556955248260] — cascade rejected
- Bungoma (KEN) [32016919B68325359473156] — cascade rejected
- Embu (KEN) [32016919B43560273720920] — cascade rejected
- Kajiado (KEN) [32016919B31527762068828] — cascade rejected
- Kiambu (KEN) [32016919B11020559484650] — cascade rejected
- Kirinyaga (KEN) [32016919B58720683486854] — cascade rejected
- Kwale (KEN) [32016919B50438423394723] — cascade rejected
- Murang'a (KEN) [32016919B92229445677015] — cascade rejected
- Nyamira (KEN) [32016919B45734544235065] — cascade gap_no_json
- Samburu (KEN) [32016919B77230315601578] — cascade rejected
- Siaya (KEN) [32016919B12007380424127] — cascade rejected
- Tana River (KEN) [32016919B56782604912852] — cascade rejected
- Tharaka (KEN) [32016919B40030396675644] — cascade rejected
- West Pokot (KEN) [32016919B96045830258165] — cascade rejected
- Kampong Speu (KHM) [37992800B46036584412355] — cascade rejected
- Koh Kong (KHM) [37992800B81044157598883] — cascade rejected
- Ratanakiri Province (KHM) [37992800B4485162085463] — cascade rejected
- Christ Church Nichola Town (KNA) [52472329B57902249562742] — cascade rejected
- Saint Anne Sandy Point (KNA) [52472329B96254136738283] — cascade rejected
- Saint George Basseterre (KNA) [52472329B55778484611891] — cascade rejected
- Saint John Capisterre (KNA) [52472329B65639645183115] — cascade rejected
- Saint John Figtree (KNA) [52472329B19766585583682] — cascade rejected
- Saint Mary Cayon (KNA) [52472329B33043462803625] — cascade rejected
- Saint Paul Capisterre (KNA) [52472329B35296791475509] — cascade rejected
- Saint Paul Charlestown (KNA) [52472329B33869241417022] — cascade rejected
- Saint Thomas Lowland (KNA) [52472329B68765441097226] — cascade rejected
- Saint Thomas Middle Island (KNA) [52472329B72200716330993] — cascade gap_no_json
- Bong (LBR) [1627179B61083292869492] — cascade rejected
- Nimba (LBR) [1627179B84371361469065] — cascade rejected
- Ajdabiya (LBY) [10800210B39782956615971] — cascade rejected
- Al Butnan (LBY) [10800210B28216506156245] — cascade rejected
- Al Jufrah (LBY) [10800210B94224648391824] — cascade rejected
- Al Qubbah (LBY) [10800210B44488917334986] — cascade rejected
- Surt (LBY) [10800210B41812565387288] — cascade rejected
- Canaries (LCA) [63095687B90177859016877] — cascade gap_no_json
- Vieux Fort (LCA) [63095687B63570319440385] — cascade rejected
- Triesen (LIE) [41692755B66371769109520] — cascade rejected
- Eastern Province (LKA) [99731895B51072878877669] — cascade rejected
- North Western Province (LKA) [99731895B5260290378804] — cascade rejected
- Northern Province (LKA) [99731895B93054189817547] — cascade rejected
- Panevezys County (LTU) [39236102B83915359981162] — cascade rejected
- Canton Echternach (LUX) [76397094B75044033408583] — cascade rejected
- Canton Grevenmacher (LUX) [76397094B81286574502905] — cascade gap_no_json
- Ludzas novads (LVA) [71098776B32517746264485] — cascade rejected
- Ropažu novads (LVA) [71098776B49730814014776] — cascade rejected
- Oriental (MAR) [70788906B40056535803135] — cascade rejected
- Souss-Massa (MAR) [70788906B1820144472977] — cascade rejected
- Dubasari (MDA) [25212430B37177221829666] — cascade rejected
- Floresti (MDA) [25212430B38040597710669] — cascade rejected
- Soldanesti (MDA) [25212430B52468939139965] — cascade rejected
- Androy (MDG) [27540722B38453733722382] — cascade rejected
- Betsiboka (MDG) [27540722B63964985004787] — cascade rejected
- Bongolava (MDG) [27540722B68546220644411] — cascade rejected
- Faafu (MDV) [51498476B50236467063056] — cascade rejected
- Raa (MDV) [51498476B18155918690693] — cascade rejected
- Aur (MHL) [77969171B77738089577037] — cascade rejected
- Southwest (MKD) [19869673B24262378327284] — cascade rejected
- Birgu (MLT) [83640313B14397888835877] — cascade rejected
- Birkirkara (MLT) [83640313B10359673671978] — cascade rejected
- Ghasri (MLT) [83640313B97822985297737] — cascade rejected
- Gudja (MLT) [83640313B29565670809924] — cascade rejected
- Siġġiewi (MLT) [83640313B83137316861428] — cascade rejected
- Swieqi (MLT) [83640313B16668515866528] — cascade rejected
- Xewkija (MLT) [83640313B46186135646579] — cascade rejected
- Żejtun (MLT) [83640313B88881158567089] — cascade rejected
- Berane Municipality (MNE) [59799669B93779420845023] — cascade rejected
- Budva Municipality (MNE) [59799669B20110685483927] — cascade rejected
- Danilovgrad Municipality (MNE) [59799669B12564288388297] — cascade rejected
- Kolašin Municipality (MNE) [59799669B48420505719641] — cascade rejected
- Kotor Municipality (MNE) [59799669B80293643035426] — cascade rejected
- Petnjica Municipality (MNE) [59799669B78864851615199] — cascade rejected
- Podgorica Municipality (MNE) [59799669B20319020653405] — cascade rejected
- Tivat Municipality (MNE) [59799669B7591395216485] — cascade rejected
- Žabljak Municipality (MNE) [59799669B41052051546873] — cascade rejected
- Bulgan (MNG) [14279143B49613281560709] — cascade rejected
- Dornod (MNG) [14279143B35762276870520] — cascade rejected
- Inhambane (MOZ) [27363107B61969177237563] — cascade rejected
- Niassa (MOZ) [27363107B36451567951769] — cascade rejected
- Hodh ech Chargui (MRT) [64602211B22115476481884] — cascade rejected
- Black River (MUS) [65221844B99203907341133] — cascade rejected
- Savanne (MUS) [65221844B93866494923153] — cascade rejected
- St. Brandon (MUS) [65221844B12885462064369] — cascade rejected
- Hardap (NAM) [33880854B64734184432756] — cascade rejected
- Khomas (NAM) [33880854B65893852220593] — cascade rejected
- Dossa (NER) [87150794B47488127174201] — cascade rejected
- Niamey (NER) [87150794B29979307394387] — cascade gap_no_json
- Tahoua/Agadez (NER) [87150794B58281898249288] — cascade rejected
- Delta (NGA) [27671186B69086015704361] — cascade rejected
- Niger (NGA) [27671186B79778155682183] — cascade gap_no_json
- Rivers (NGA) [27671186B95832466049157] — cascade rejected
- Sokoto (NGA) [27671186B99510750195830] — cascade rejected
- Carazo (NIC) [94367503B26309730772905] — cascade rejected
- Jinotega (Departamento) (NIC) [94367503B48061873039178] — cascade rejected
- Managua (NIC) [94367503B81766766698586] — cascade rejected
- Matagalpa (Departemento) (NIC) [94367503B41972548719200] — cascade rejected
- Rivas (NIC) [94367503B70144399425035] — cascade rejected
- South Atlantic Autonomous Region (NIC) [94367503B33867790321270] — cascade rejected
- Liku (NIU) [93272968B39016058610074] — cascade rejected
- Tuapa (NIU) [93272968B79995440519868] — cascade rejected
- Vaiea (NIU) [93272968B84240109118138] — cascade rejected
- Agder (NOR) [71437522B35395315697437] — cascade rejected
- Rogaland (NOR) [71437522B34429177417176] — cascade rejected
- Trøndelag (NOR) [71437522B86105181076448] — cascade rejected
- Lumbini (NPL) [38925275B41812398098692] — cascade rejected
- Manawatu-Wanganui Region (NZL) [40311993B31372788647917] — cascade rejected
- Nelson Region (NZL) [40311993B93133537770676] — cascade rejected
- Southland Region (NZL) [40311993B33496206587618] — cascade rejected
- Taranaki Region (NZL) [40311993B7212192632593] — cascade rejected
- West Coast Region (NZL) [40311993B79805700367517] — cascade rejected
- Ad Dakhiliyah (OMN) [34121849B25434331600406] — cascade rejected
- Al Batinah (OMN) [34121849B71010913728332] — cascade rejected
- Comarca Emberá-Wounaan (PAN) [82927092B81098200763462] — cascade rejected
- Comarca Guna Yala (PAN) [82927092B30537193423783] — cascade rejected
- Provincia de Coclé (PAN) [82927092B90628020941788] — cascade rejected
- Ica (PER) [1875124B25343038633883] — cascade rejected
- Moquegua (PER) [1875124B48847835594727] — cascade rejected
- Piura (PER) [1875124B64829338827261] — cascade rejected
- Angaur (PLW) [51375826B68373509078236] — cascade rejected
- Ngaraard (PLW) [51375826B48991434772650] — cascade rejected
- Ngarchelong (PLW) [51375826B16617280953256] — cascade rejected
- Chimbu (Simbu) Province (PNG) [602756B7407698878652] — cascade rejected
- Eastern Highlands Province (PNG) [602756B92248307115505] — cascade gap_no_json
- Enga Province (PNG) [602756B18903489245073] — cascade rejected
- Hela Province (PNG) [602756B92146969266961] — cascade rejected
- Milne Bay Province (PNG) [602756B70880514631076] — cascade rejected
- National Capital District (PNG) [602756B89852769449867] — cascade rejected
- Northern (Oro) Province (PNG) [602756B63375710548767] — cascade rejected
- Western Province (PNG) [602756B48983107143165] — cascade rejected
- Greater Poland Voivodeship (POL) [17162690B71775569625336] — cascade rejected
- Puerto Rico (PRI) [66186276B86072070009793] — cascade rejected
- BEJA (PRT) [24955722B69535494870966] — cascade rejected
- BRAGA (PRT) [24955722B56624562889325] — cascade rejected
- COIMBRA (PRT) [24955722B78831183552196] — cascade rejected
- Al Sheehaniya (QAT) [59647477B8883927479068] — cascade rejected
- Al Wakra (QAT) [59647477B6455548774572] — cascade rejected
- ALBA (ROU) [36066543B89779678405362] — cascade rejected
- ARAD (ROU) [36066543B54316219236217] — cascade rejected
- BRAILA (ROU) [36066543B36343129004237] — cascade rejected
- COVASNA (ROU) [36066543B24619858626166] — cascade rejected
- GIURGIU (ROU) [36066543B2949768471564] — cascade rejected
- HARGHITA (ROU) [36066543B14518908529982] — cascade rejected
- SATU MARE (ROU) [36066543B37248446823778] — cascade rejected
- TELEORMAN (ROU) [36066543B97406375074903] — cascade rejected
- Kabardino-Balkaria (RUS) [28173009B46612801043871] — cascade rejected
- Republic of Mordovia (RUS) [28173009B16834140201491] — cascade rejected
- Hayel Region (SAU) [25081817B30843703179747] — cascade rejected
- South Darfur (SDN) [86620642B33888251991816] — cascade rejected
- Sedhiou (SEN) [71046170B19178449543377] — cascade rejected
- NORTH REGION (SGP) [49756563B73572011151336] — cascade rejected
- Capital Territory (Honiara) (SLB) [17018030B49873759306190] — cascade rejected
- Central (SLB) [17018030B21762340724861] — cascade rejected
- Temotu (SLB) [17018030B19935783635883] — cascade rejected
- Western (SLB) [17018030B8659224027401] — cascade rejected
- Departamento de Chalatenango (SLV) [98794003B29721732456698] — cascade rejected
- Bakool (SOM) [83879307B58207540839705] — cascade rejected
- Sanaag (SOM) [83879307B13610404434600] — cascade rejected
- Togdheer (SOM) [83879307B67680758004346] — cascade rejected
- Nisava District (SRB) [41074048B35657283611645] — cascade rejected
- North Banat District (SRB) [41074048B51566569224291] — cascade rejected
- Marowijne (SUR) [93550828B14879660189767] — cascade rejected
- Sipaliwini (SUR) [93550828B83086528091097] — cascade rejected
- Region of Nitra (SVK) [25762395B46915118171536] — cascade rejected
- Manzini (SWZ) [75366066B3567364273406] — cascade rejected
- Anse Boile (SYC) [4304713B33324691861484] — cascade rejected
- Au Cap (SYC) [4304713B21107318630465] — cascade rejected
- Baie Lazar (SYC) [4304713B38530476923333] — cascade rejected
- Beau Vallo (SYC) [4304713B88598061182448] — cascade rejected
- Cascade (SYC) [4304713B24501722208733] — cascade rejected
- Chari-Baguirmi (TCD) [23847190B26801534542350] — cascade rejected
- Kanem (TCD) [23847190B36105987279194] — cascade rejected
- Ang Thong Province (THA) [36821470B13392591504269] — cascade rejected
- Nakhon Nayok Province (THA) [36821470B61535785460971] — cascade rejected
- Nakhon Phanom Province (THA) [36821470B33387239802611] — cascade rejected
- Nakhon Ratchasima Province (THA) [36821470B25997690360286] — cascade rejected
- Narathiwat Province (THA) [36821470B28924551841133] — cascade rejected
- Prachin Buri Province (THA) [36821470B81436549800024] — cascade rejected
- Prachuap Khiri Khan Province (THA) [36821470B69255687394343] — cascade rejected
- Rayong Province (THA) [36821470B65269516307076] — cascade rejected
- Roi Et Province (THA) [36821470B96343765829948] — cascade rejected
- Sing Buri Province (THA) [36821470B69138836783186] — cascade rejected
- Surat Thani Province (THA) [36821470B94320894939793] — cascade rejected
- Trang Province (THA) [36821470B70022128015779] — cascade rejected
- Udon Thani Province (THA) [36821470B31576844110237] — cascade rejected
- Yasothon Province (THA) [36821470B86493246441872] — cascade rejected
- Ainaro (TLS) [58719522B96669271034989] — cascade rejected
- Ha'apai (TON) [12702645B14719640472686] — cascade rejected
- Diego Martin (TTO) [22272344B56659955629338] — cascade rejected
- Princes Town (TTO) [22272344B24277435757602] — cascade rejected
- Rio Claro-Mayaro (TTO) [22272344B97643437657922] — cascade rejected
- San Fernando (TTO) [22272344B37363472324960] — cascade rejected
- Ariana (TUN) [13205935B58390004509121] — cascade rejected
- Ben Arous (TUN) [13205935B75715054307065] — cascade rejected
- El Kef (TUN) [13205935B49538157477352] — cascade rejected
- Monastir (TUN) [13205935B50453639335401] — cascade rejected
- Adana (TUR) [25984515B95172477822815] — cascade rejected
- Erzincan (TUR) [25984515B21238382887484] — cascade rejected
- Kütahya (TUR) [25984515B47044460443496] — cascade rejected
- Muş (TUR) [25984515B88478081264350] — cascade rejected
- Rize (TUR) [25984515B47778459062669] — cascade rejected
- Sakarya (TUR) [25984515B30494634933389] — cascade rejected
- Yalova (TUR) [25984515B60423683749854] — cascade rejected
- Çorum (TUR) [25984515B57743432888015] — cascade rejected
- Niutao (TUV) [17741764B1294645335794] — cascade rejected
- Nantou County (TWN) [90331920B80042697765976] — cascade rejected
- Kagera (TZA) [36957248B48065738140082] — cascade rejected
- Manyara (TZA) [36957248B99133684808243] — cascade rejected
- Mwanza (TZA) [36957248B97200142584881] — cascade rejected
- Njombe (TZA) [36957248B16645806994912] — cascade rejected
- Rukwa (TZA) [36957248B68200678446738] — cascade rejected
- South Pemba (TZA) [36957248B25003810903493] — cascade rejected
- Zanzibar Urban/West (TZA) [36957248B66874645654546] — cascade rejected
- Cherkasy Oblast (UKR) [14850775B95678810793770] — cascade rejected
- Chernivtsi Oblast (UKR) [14850775B35593196550103] — cascade rejected
- Kherson Oblast (UKR) [14850775B65901307765467] — cascade rejected
- Cerro Largo (URY) [27058087B72518212949854] — cascade rejected
- Durazno (URY) [27058087B99783771080652] — cascade rejected
- Salto (URY) [27058087B51474914010310] — cascade rejected
- San José (URY) [27058087B9919519605551] — cascade rejected
- Florida (USA) [66186276B65591139260314] — cascade gap_no_json
- Indiana (USA) [66186276B82803899326534] — cascade gap_no_json
- Massachusetts (USA) [66186276B15934532614691] — cascade rejected
- Missouri (USA) [66186276B13694661525286] — cascade rejected
- Ohio (USA) [66186276B76680759932915] — cascade rejected
- Saint Patrick (VCT) [94954027B24043744256815] — cascade rejected
- Anzoátegui (VEN) [42786344B73501178505024] — cascade rejected
- Aragua (VEN) [42786344B2655295482970] — cascade rejected
- Delta Amacuro (VEN) [42786344B20573203446638] — cascade gap_no_json
- British Virgin Islands (VGB) [SYN-VGB] — cascade rejected
- Bình Dương (VNM) [63759600B4649941622975] — cascade rejected
- Bình Định (VNM) [63759600B9901642676381] — cascade rejected
- Bắc Giang (VNM) [63759600B37262939240335] — cascade rejected
- Cà Mau (VNM) [63759600B81181225404594] — cascade rejected
- Ho Chi Minh (VNM) [63759600B80663352659785] — cascade gap_no_json
- Hà Tĩnh (VNM) [63759600B52412632417993] — cascade rejected
- Quảng Nam (VNM) [63759600B74453713760270] — cascade rejected
- Thái Nguyên (VNM) [63759600B68663063324919] — cascade rejected
- Torba (VUT) [32282491B8417950609019] — cascade rejected
- Wallis and Futuna Islands (WLF) [SYN-WLF] — cascade rejected
- Gaga'ifomauga (WSM) [40696546B1701315009328] — cascade rejected
- Palauli (WSM) [40696546B72194673836531] — cascade rejected
- Abyan Governorate (YEM) [18629408B92684990065302] — cascade rejected
- Al Hudaydah Governorate (YEM) [18629408B71394624267216] — cascade rejected
- Central (ZMB) [6923714B60407914126357] — cascade rejected
- Muchinga (ZMB) [6923714B61233419501629] — cascade rejected
- Harare (ZWE) [88200057B87996012089813] — cascade rejected
- Midlands (ZWE) [88200057B27236199640876] — cascade rejected
### Still uncovered by name — rerate partial at cap (436; previous final kept)

- Bamyan (AFG) [12653393B40451261903281] — rerate pairs 0/6, ok 0
- Ghanzi (AFG) [12653393B29313712249365] — rerate pairs 0/6, ok 0
- Logar (AFG) [12653393B769191277822] — rerate pairs 0/6, ok 0
- Paktika (AFG) [12653393B93572570471663] — rerate pairs 0/6, ok 0
- Luanda (AGO) [26408823B17220104796328] — rerate pairs 0/6, ok 0
- Andorra la Vella (AND) [23515209B24107209170284] — rerate pairs 0/6, ok 0
- Escaldes-Engordany (AND) [23515209B43580600008856] — rerate pairs 0/6, ok 0
- Lori (ARM) [6114869B99267739496878] — rerate pairs 0/6, ok 0
- New South Wales (AUS) [82085004B21656044714531] — rerate pairs 0/6, ok 0
- Kärnten (AUT) [97560089B55365172259742] — rerate pairs 0/6, ok 0
- Salzburg (AUT) [97560089B65158936715310] — rerate pairs 0/6, ok 0
- Steiermark (AUT) [97560089B87855108402029] — rerate pairs 0/6, ok 0
- Vorarlberg (AUT) [97560089B20931628540879] — rerate pairs 0/6, ok 0
- Brussels Hoofdstedelijk (BEL) [27649430B17719898407236] — rerate pairs 0/6, ok 0
- Wallonne Gewest (BEL) [27649430B38670918582344] — rerate pairs 0/6, ok 0
- Cascades (BFA) [92566538B65696039363280] — rerate pairs 0/6, ok 0
- Centre-Est (BFA) [92566538B37033565003987] — rerate pairs 0/6, ok 0
- Est (BFA) [92566538B57532963969301] — rerate pairs 0/6, ok 0
- Barisal (BGD) [32408957B31852228482374] — rerate pairs 0/6, ok 0
- Chittagong (BGD) [32408957B94023193097291] — rerate pairs 0/6, ok 0
- Rajshani (BGD) [32408957B27409320841034] — rerate pairs 0/6, ok 0
- Sylhet (BGD) [32408957B58397560032916] — rerate pairs 0/6, ok 0
- Kyustendil (BGR) [22928101B44341321223640] — rerate pairs 0/6, ok 0
- Plovdiv (BGR) [22928101B63653503228719] — rerate pairs 0/6, ok 0
- Ruse (BGR) [22928101B77314555344177] — rerate pairs 0/6, ok 0
- Shumen (BGR) [22928101B51752222739071] — rerate pairs 0/6, ok 0
- Silistra (BGR) [22928101B76058973774161] — rerate pairs 0/6, ok 0
- Stara Zagora (BGR) [22928101B69206981842261] — rerate pairs 0/6, ok 0
- Northern Governorate (BHR) [46075475B93510634474911] — rerate pairs 0/6, ok 0
- Berry Islands (BHS) [57655419B63031142172255] — rerate pairs 0/6, ok 0
- Central Abaco (BHS) [57655419B6063467597350] — rerate pairs 0/6, ok 0
- Central Andros (BHS) [57655419B10554343974074] — rerate pairs 0/6, ok 0
- Harbour Island (BHS) [57655419B64917905581576] — rerate pairs 0/6, ok 0
- Hope Town (BHS) [57655419B91019969534321] — rerate pairs 0/6, ok 0
- South Andros (BHS) [57655419B29435673895959] — rerate pairs 0/6, ok 0
- Brčko District (BIH) [54001226B82378099338701] — rerate pairs 0/6, ok 0
- Federation of Bosnia and Herzegovina (BIH) [54001226B17629474923252] — rerate pairs 0/6, ok 0
- Chuquisaca (BOL) [26024454B30905576957948] — rerate pairs 0/6, ok 0
- Parana (BRA) [14911670B30315977547221] — rerate pairs 0/6, ok 0
- Saint Michael (BRB) [18249212B34902747010981] — rerate pairs 0/6, ok 0
- Dagana (BTN) [66845921B15316385818209] — rerate pairs 0/6, ok 0
- Alberta (CAN) [82249235B5553315981608] — rerate pairs 0/6, ok 0
- Northwest Territories (CAN) [82249235B82395866892480] — rerate pairs 0/6, ok 0
- Quebec (CAN) [82249235B52639524229375] — rerate pairs 0/6, ok 0
- Aargau (CHE) [70761945B11338788345342] — rerate pairs 0/6, ok 0
- Basel-Landschaft (CHE) [70761945B84766611276082] — rerate pairs 0/6, ok 0
- Basel-Stadt (CHE) [70761945B62987387977087] — rerate pairs 0/6, ok 0
- Glarus (CHE) [70761945B11753136967749] — rerate pairs 0/6, ok 0
- Luzern (CHE) [70761945B29073934101403] — rerate pairs 0/6, ok 0
- Schwyz (CHE) [70761945B29858350399599] — rerate pairs 0/6, ok 0
- St. Gallen (CHE) [70761945B27205007293794] — rerate pairs 0/6, ok 0
- Uri (CHE) [70761945B76174754463268] — rerate pairs 0/6, ok 0
- Vaud (CHE) [70761945B85268669280160] — rerate pairs 0/6, ok 0
- Guangxi Zhuang Autonomous Region (CHN) [43563684B59914390554750] — rerate pairs 0/6, ok 0
- Guizhou Province (CHN) [43563684B78583622565599] — rerate pairs 0/6, ok 0
- Liaoning Province (CHN) [43563684B26929678147954] — rerate pairs 0/6, ok 0
- Shanxi Province (CHN) [43563684B34303967365755] — rerate pairs 0/6, ok 0
- Denguele (CIV) [83157122B12160353323799] — rerate pairs 0/6, ok 0
- District Autonome D'Abidjan (CIV) [83157122B76853064397847] — rerate pairs 0/6, ok 0
- Lagunes (CIV) [83157122B73612976130091] — rerate pairs 0/6, ok 0
- Woroba (CIV) [83157122B58892240487392] — rerate pairs 0/6, ok 0
- South-West (CMR) [27767025B54850051814081] — rerate pairs 0/6, ok 0
- West (CMR) [27767025B65871807342439] — rerate pairs 0/6, ok 0
- Lualaba (COD) [28894549B83017556697567] — rerate pairs 0/6, ok 0
- Brazzaville (COG) [67827341B64489104323901] — rerate pairs 0/6, ok 0
- Kouilou (COG) [67827341B19376310286278] — rerate pairs 0/6, ok 0
- Pointe-Noire (COG) [67827341B24651927925898] — rerate pairs 0/6, ok 0
- Pool (COG) [67827341B26824927831038] — rerate pairs 0/6, ok 0
- Anjouan (COM) [22816118B92166148047088] — rerate pairs 0/6, ok 0
- Grande Comore (COM) [22816118B95538827312271] — rerate pairs 0/6, ok 0
- Moheli (COM) [22816118B12510721755829] — rerate pairs 0/6, ok 0
- Provincia Alajuela (CRI) [80129987B16009817839121] — rerate pairs 0/6, ok 0
- Provincia Cartago (CRI) [80129987B41200343148036] — rerate pairs 0/6, ok 0
- Ciego de Avila (CUB) [62585838B567940379550] — rerate pairs 0/6, ok 0
- Paphos (CYP) [96831152B51101341403775] — rerate pairs 0/6, ok 0
- Saarland (DEU) [10402087B83775792336645] — rerate pairs 0/6, ok 0
- Saint Paul (DMA) [96108325B20095781885743] — rerate pairs 0/6, ok 0
- Distrito Nacional (DOM) [93820187B18367237384541] — rerate pairs 0/6, ok 0
- Duarte (DOM) [93820187B82172394786860] — rerate pairs 0/6, ok 0
- Espaillat (DOM) [93820187B79517068656032] — rerate pairs 0/6, ok 0
- Monte Cristi (DOM) [93820187B76809517426648] — rerate pairs 0/6, ok 0
- Peravia (DOM) [93820187B81904580242426] — rerate pairs 0/6, ok 0
- Puerto Plata (DOM) [93820187B75937606305335] — rerate pairs 0/6, ok 0
- Samaná (DOM) [93820187B74439223598542] — rerate pairs 0/6, ok 0
- Sánchez Ramírez (DOM) [93820187B68802260093843] — rerate pairs 0/6, ok 0
- Pastaza (ECU) [780006B84481112392323] — rerate pairs 0/6, ok 0
- Beheira Governorate (EGY) [46179711B92366752825200] — rerate pairs 0/6, ok 0
- Minya Governate (EGY) [46179711B7819508184782] — rerate pairs 0/6, ok 0
- Port Said Governorate (EGY) [46179711B71025405794943] — rerate pairs 0/6, ok 0
- Gash-Barka Region (ERI) [12472421B57032757115732] — rerate pairs 0/6, ok 0
- Southern Red Sea Region (ERI) [12472421B84439525883962] — rerate pairs 0/6, ok 0
- Harju maakond (EST) [21999144B19319879871883] — rerate pairs 0/6, ok 0
- Hiiu maakond (EST) [21999144B58024703537367] — rerate pairs 0/6, ok 0
- Järva maakond (EST) [21999144B6110370050072] — rerate pairs 0/6, ok 0
- Jõgeva maakond (EST) [21999144B65964655866417] — rerate pairs 0/6, ok 0
- Lääne maakond (EST) [21999144B44966158001622] — rerate pairs 0/6, ok 0
- Põlva maakond (EST) [21999144B96472367616426] — rerate pairs 0/6, ok 0
- Rapla maakond (EST) [21999144B63985624838258] — rerate pairs 0/6, ok 0
- Saare maakond (EST) [21999144B33684554983834] — rerate pairs 0/6, ok 0
- Tartu maakond (EST) [21999144B18638129154840] — rerate pairs 0/6, ok 0
- Valga maakond (EST) [21999144B24079073744872] — rerate pairs 0/6, ok 0
- Addis Ababa (ETH) [75662566B5378229891244] — rerate pairs 0/6, ok 0
- Afar (ETH) [75662566B25357223982520] — rerate pairs 0/6, ok 0
- Beneshangul Gumu (ETH) [75662566B16746670119676] — rerate pairs 0/6, ok 0
- Gambela (ETH) [75662566B92391245038365] — rerate pairs 0/6, ok 0
- SNNPR (ETH) [75662566B72302855928957] — rerate pairs 0/6, ok 0
- Tigray (ETH) [75662566B45163836206557] — rerate pairs 0/6, ok 0
- Central Finland (FIN) [49019192B78555514573464] — rerate pairs 0/6, ok 0
- Finland Proper (FIN) [49019192B17994066114322] — rerate pairs 0/6, ok 0
- Keski-Pohjanmaa (FIN) [49019192B58135301868459] — rerate pairs 0/6, ok 0
- Kymenlaakso (FIN) [49019192B6444665230203] — rerate pairs 0/6, ok 0
- Northern Savonia (FIN) [49019192B62635796201807] — rerate pairs 0/6, ok 0
- Pirkanmaa (FIN) [49019192B21119876657643] — rerate pairs 0/6, ok 0
- South Karelia (FIN) [49019192B76795664887161] — rerate pairs 0/6, ok 0
- Southern Savonia (FIN) [49019192B95561484044627] — rerate pairs 0/6, ok 0
- Corse (FRA) [19338628B22604203385446] — rerate pairs 0/6, ok 0
- Normandie (FRA) [19338628B74885379641265] — rerate pairs 0/6, ok 0
- Pays de la Loire (FRA) [19338628B99642989531496] — rerate pairs 0/6, ok 0
- Provence-Alpes-Côte d'Azur (FRA) [19338628B95725112529620] — rerate pairs 0/6, ok 0
- Haut-Ogooué (GAB) [98808126B76399587683442] — rerate pairs 0/6, ok 0
- Moyen-Ogooué (GAB) [98808126B18014785017467] — rerate pairs 0/6, ok 0
- Guria (GEO) [13066534B95762165423207] — rerate pairs 0/6, ok 0
- Racha-Lechkhumi and Kvemo Svaneti (GEO) [13066534B45176100929029] — rerate pairs 0/6, ok 0
- Samegrelo-Zemo Svaneti (GEO) [13066534B80116330304733] — rerate pairs 0/6, ok 0
- Bioko Sur (GNQ) [51917635B89890013794964] — rerate pairs 0/6, ok 0
- Centro Sur Province (GNQ) [51917635B11975982083171] — rerate pairs 0/6, ok 0
- Saint John (GRD) [93511190B21658762393869] — rerate pairs 5/6, ok 5
- Kujalleq (GRL) [42512837B76623301896964] — rerate pairs 0/6, ok 0
- Qeqertalik (GRL) [42512837B82481266018751] — rerate pairs 0/6, ok 0
- Sermersooq (GRL) [42512837B19798010135006] — rerate pairs 0/6, ok 0
- Alta Verapaz (GTM) [53557124B24572600119042] — rerate pairs 0/6, ok 0
- Chiquimula (GTM) [53557124B25298484445247] — rerate pairs 0/6, ok 0
- Escuintla (GTM) [53557124B88187939081538] — rerate pairs 0/6, ok 0
- Jutiapa (GTM) [53557124B49951428420175] — rerate pairs 0/6, ok 0
- Petén (GTM) [53557124B7234641414324] — rerate pairs 0/6, ok 0
- Santa Rosa (GTM) [53557124B32978494135306] — rerate pairs 0/6, ok 0
- Sololá (GTM) [53557124B33357761119002] — rerate pairs 0/6, ok 0
- Demerara-Mahaica (GUY) [73500413B28210658685043] — rerate pairs 0/6, ok 0
- Pomeroon-Supenaam (GUY) [73500413B77355957241998] — rerate pairs 0/6, ok 0
- Upper Demerara-Berbice (GUY) [73500413B72922726177356] — rerate pairs 0/6, ok 0
- Upper Takutu-Upper Essequibo (GUY) [73500413B44928754933782] — rerate pairs 0/6, ok 0
- Comayagua (HND) [10453824B65572632187118] — rerate pairs 0/6, ok 0
- Intibucá (HND) [10453824B62561105591680] — rerate pairs 0/6, ok 0
- Lempira (HND) [10453824B36949426591135] — rerate pairs 0/6, ok 0
- Département du Sud-Est (HTI) [49955354B87386787470583] — rerate pairs 0/6, ok 0
- Csongrád-Csanád (HUN) [22733592B44371380589399] — rerate pairs 0/6, ok 0
- Heves (HUN) [22733592B80362656403521] — rerate pairs 0/6, ok 0
- Jász-Nagykun-Szolnok (HUN) [22733592B98149210561707] — rerate pairs 0/6, ok 0
- Gorontalo (IDN) [65028918B94020759558104] — rerate pairs 0/6, ok 0
- North Maluku (IDN) [65028918B51364455052819] — rerate pairs 0/6, ok 0
- Papua (IDN) [65028918B16658067687714] — rerate pairs 0/6, ok 0
- Riau (IDN) [65028918B11286430647546] — rerate pairs 0/6, ok 0
- West Nusa Tenggara (IDN) [65028918B98829509874887] — rerate pairs 0/6, ok 0
- Andaman and Nicobar Islands (IND) [1811400B21325138943523] — rerate pairs 0/6, ok 0
- Andhra Pradesh (IND) [1811400B84418948762846] — rerate pairs 0/6, ok 0
- Bihār (IND) [1811400B26595099860318] — rerate pairs 0/6, ok 0
- Chhattīsgarh (IND) [1811400B70654311394581] — rerate pairs 0/6, ok 0
- Delhi (IND) [1811400B23625213884851] — rerate pairs 0/6, ok 0
- Goa (IND) [1811400B6111924962807] — rerate pairs 0/6, ok 0
- Gujarāt (IND) [1811400B80305611676067] — rerate pairs 0/6, ok 0
- Ladākh (IND) [1811400B23769854471902] — rerate pairs 0/6, ok 0
- Odisha (IND) [1811400B82358585030651] — rerate pairs 0/6, ok 0
- Telangāna (IND) [1811400B25711494603400] — rerate pairs 0/6, ok 0
- Ardabil (IRN) [17685810B90918579754309] — rerate pairs 0/6, ok 0
- Bushehr (IRN) [17685810B83340129779815] — rerate pairs 0/6, ok 0
- Lorestan (IRN) [17685810B13889842409055] — rerate pairs 0/6, ok 0
- Mazandaran (IRN) [17685810B76974127550435] — rerate pairs 0/6, ok 0
- Mazandaran (IRN) [17685810B10287014873220] — rerate pairs 0/6, ok 0
- West Azerbaijan (IRN) [17685810B23440170667410] — rerate pairs 0/6, ok 0
- Al-Muthanna (IRQ) [90741666B65782159470120] — rerate pairs 0/6, ok 0
- Northeastern Region (ISL) [53860390B58519509441334] — rerate pairs 0/6, ok 0
- Western Region (ISL) [53860390B73804128945228] — rerate pairs 0/6, ok 0
- Isole (ITA) [72843720B81376294924159] — rerate pairs 0/6, ok 0
- Nord-Est (ITA) [72843720B59566147937015] — rerate pairs 0/6, ok 0
- Nord-Ovest (ITA) [72843720B99597932318450] — rerate pairs 0/6, ok 0
- Hanover (JAM) [11528761B48390883640410] — rerate pairs 0/6, ok 0
- Kingston (JAM) [11528761B95441286388390] — rerate pairs 0/6, ok 0
- Saint Andrew (JAM) [11528761B58908339710294] — rerate pairs 0/6, ok 0
- Amman (JOR) [50493656B53844896346683] — rerate pairs 0/6, ok 0
- Balqa (JOR) [50493656B62478729305943] — rerate pairs 0/6, ok 0
- Madaba (JOR) [50493656B40052368003294] — rerate pairs 0/6, ok 0
- Mafraq (JOR) [50493656B24919758862355] — rerate pairs 0/6, ok 0
- Zarqa (JOR) [50493656B99152079712432] — rerate pairs 0/6, ok 0
- Mie Prefecture (JPN) [47310658B36253982271084] — rerate pairs 0/6, ok 0
- Nagasaki Prefecture (JPN) [47310658B82893106270036] — rerate pairs 0/6, ok 0
- Niigata (JPN) [47310658B84734951454670] — rerate pairs 0/6, ok 0
- Shizuoka (JPN) [47310658B25198997079345] — rerate pairs 0/6, ok 0
- Tokyo (JPN) [47310658B199342310790] — rerate pairs 0/6, ok 0
- Baringo (KEN) [32016919B50719068904883] — rerate pairs 0/6, ok 0
- Bomet (KEN) [32016919B53683499362611] — rerate pairs 0/6, ok 0
- Elgeyo-Marakwet (KEN) [32016919B59887050611600] — rerate pairs 0/6, ok 0
- Isiolo (KEN) [32016919B62684442090944] — rerate pairs 0/6, ok 0
- Kakamega (KEN) [32016919B72187572718143] — rerate pairs 0/6, ok 0
- Kericho (KEN) [32016919B28150779100642] — rerate pairs 0/6, ok 0
- Kilifi (KEN) [32016919B27781338411646] — rerate pairs 0/6, ok 0
- Kisii (KEN) [32016919B92888924192138] — rerate pairs 0/6, ok 0
- Machakos (KEN) [32016919B39119671019936] — rerate pairs 0/6, ok 0
- Makueni (KEN) [32016919B42227953152284] — rerate pairs 0/6, ok 0
- Meru (KEN) [32016919B42702125036935] — rerate pairs 0/6, ok 0
- Nakuru (KEN) [32016919B58088177642376] — rerate pairs 0/6, ok 0
- Nandi (KEN) [32016919B10848562282373] — rerate pairs 0/6, ok 0
- Nyandarua (KEN) [32016919B99956097556155] — rerate pairs 0/6, ok 0
- Taita Taveta (KEN) [32016919B21030921481039] — rerate pairs 0/6, ok 0
- Trans Nzoia (KEN) [32016919B1149170155930] — rerate pairs 0/6, ok 0
- Vihiga (KEN) [32016919B20488296424250] — rerate pairs 0/6, ok 0
- Sejong (KOR) [68945753B58129180850627] — rerate pairs 0/6, ok 0
- Xaisomboun (LAO) [31783359B37921942896223] — rerate pairs 0/6, ok 0
- Beyrouth (LBN) [68408151B13555465262434] — rerate pairs 0/6, ok 0
- Bomi (LBR) [1627179B80972729563959] — rerate pairs 0/6, ok 0
- Gbarpolu (LBR) [1627179B68944354302681] — rerate pairs 0/6, ok 0
- Wadi al Hayaa (LBY) [10800210B2800497533490] — rerate pairs 0/6, ok 0
- Laborie (LCA) [63095687B42817258586373] — rerate pairs 0/6, ok 0
- Micoud (LCA) [63095687B12253142447206] — rerate pairs 0/6, ok 0
- Balzers (LIE) [41692755B63992629942054] — rerate pairs 0/6, ok 0
- Mauren (LIE) [41692755B54662867343220] — rerate pairs 0/6, ok 0
- Planken (LIE) [41692755B23424129986871] — rerate pairs 0/6, ok 0
- Triesenberg (LIE) [41692755B18610673403937] — rerate pairs 0/6, ok 0
- Central Province (LKA) [99731895B28050807675820] — rerate pairs 0/6, ok 0
- Southern Province (LKA) [99731895B60977758614393] — rerate pairs 0/6, ok 0
- Uva Province (LKA) [99731895B77537271836321] — rerate pairs 0/6, ok 0
- Butha-Buthe District (LSO) [63558799B80267127102175] — rerate pairs 0/6, ok 0
- Thaba-Tseka District (LSO) [63558799B97764260128978] — rerate pairs 0/6, ok 0
- Marijampole County (LTU) [39236102B36357844716419] — rerate pairs 0/6, ok 0
- Taurage County (LTU) [39236102B1026114868474] — rerate pairs 0/6, ok 0
- Aizkraukles novads (LVA) [71098776B85643540098422] — rerate pairs 0/6, ok 0
- Alūksnes novads (LVA) [71098776B79799475449991] — rerate pairs 0/6, ok 0
- Dienvidkurzemes novads (LVA) [71098776B71258051821866] — rerate pairs 0/6, ok 0
- Preiļu novads (LVA) [71098776B20667457444759] — rerate pairs 0/6, ok 0
- Salaspils novads (LVA) [71098776B26557032040822] — rerate pairs 0/6, ok 0
- Saulkrastu novads (LVA) [71098776B45130970792207] — rerate pairs 0/6, ok 0
- Valmieras novads (LVA) [71098776B18023994711883] — rerate pairs 0/6, ok 0
- Ventspils (LVA) [71098776B54416336216712] — rerate pairs 0/6, ok 0
- Drâa-Tafilalet (MAR) [70788906B26242154300952] — rerate pairs 0/6, ok 0
- Tangier-Tetouan-Al Hoceima (MAR) [70788906B66040098455254] — rerate pairs 0/6, ok 0
- Balti (MDA) [25212430B53322619224262] — rerate pairs 0/6, ok 0
- Cahul (MDA) [25212430B51059014460141] — rerate pairs 0/6, ok 0
- Cimislia (MDA) [25212430B51243918943413] — rerate pairs 0/6, ok 0
- Telenesti (MDA) [25212430B80524279714584] — rerate pairs 0/6, ok 0
- Alaotra-Mangoro (MDG) [27540722B20631024421355] — rerate pairs 0/6, ok 0
- Analanjirofo (MDG) [27540722B29762949035073] — rerate pairs 0/6, ok 0
- Melaky (MDG) [27540722B85261442939952] — rerate pairs 0/6, ok 0
- Menabe (MDG) [27540722B66660932242608] — rerate pairs 0/6, ok 0
- Sofia (MDG) [27540722B38694577181717] — rerate pairs 0/6, ok 0
- Haa Dhaalu (MDV) [51498476B19903504900827] — rerate pairs 0/6, ok 0
- Majuro (MHL) [77969171B5098285569707] — rerate pairs 0/6, ok 0
- Kayes (MLI) [92416918B67011525583155] — rerate pairs 0/6, ok 0
- Koulikouro (MLI) [92416918B61022065682725] — rerate pairs 0/6, ok 0
- Sikasso (MLI) [92416918B9364304684584] — rerate pairs 0/6, ok 0
- Mellieħa (MLT) [83640313B7434934757616] — rerate pairs 0/6, ok 0
- Santa Venera (MLT) [83640313B42870636526721] — rerate pairs 0/6, ok 0
- Bijelo Polje Municipality (MNE) [59799669B20349667855259] — rerate pairs 0/6, ok 0
- Herceg Novi Municipality (MNE) [59799669B9703090978387] — rerate pairs 0/6, ok 0
- Pljevlja Municipality (MNE) [59799669B58100018961631] — rerate pairs 0/6, ok 0
- Govi-Altai (MNG) [14279143B39885639062119] — rerate pairs 0/6, ok 0
- Ömnögovi (MNG) [14279143B52126529381065] — rerate pairs 0/6, ok 0
- Sofala (MOZ) [27363107B69852241850831] — rerate pairs 0/6, ok 0
- Grand Port (MUS) [65221844B660734165567] — rerate pairs 0/6, ok 0
- Moka (MUS) [65221844B64352145242214] — rerate pairs 0/6, ok 0
- Malacca (MYS) [15666254B45695250728659] — rerate pairs 0/6, ok 0
- Karas (NAM) [33880854B69863127771221] — rerate pairs 0/6, ok 0
- Omaheke (NAM) [33880854B27729008722613] — rerate pairs 0/6, ok 0
- Otjozondjupa (NAM) [33880854B88782591640533] — rerate pairs 0/6, ok 0
- Tillaberi (NER) [87150794B24708462658640] — rerate pairs 0/6, ok 0
- Adamawa (NGA) [27671186B49737451005073] — rerate pairs 0/6, ok 0
- Oyo (NGA) [27671186B56513237316251] — rerate pairs 0/6, ok 0
- Boaco (NIC) [94367503B94735481042460] — rerate pairs 0/6, ok 0
- Chontales (NIC) [94367503B5776780049527] — rerate pairs 0/6, ok 0
- Granada (NIC) [94367503B26829213243408] — rerate pairs 0/6, ok 0
- Madriz (NIC) [94367503B56642323258301] — rerate pairs 0/6, ok 0
- Masaya (NIC) [94367503B55220527661789] — rerate pairs 0/6, ok 0
- Nueva Segovia (NIC) [94367503B21824249781169] — rerate pairs 0/6, ok 0
- Rio San Juan (NIC) [94367503B51750357600402] — rerate pairs 0/6, ok 0
- Alofi North (NIU) [93272968B57426624534658] — rerate pairs 0/6, ok 0
- Alofi South (NIU) [93272968B84066650409930] — rerate pairs 0/6, ok 0
- Hikutavake (NIU) [93272968B4423412382248] — rerate pairs 0/6, ok 0
- Troms og Finnmark (NOR) [71437522B84427958303197] — rerate pairs 0/6, ok 0
- Gandaki (NPL) [38925275B44970447822435] — rerate pairs 0/6, ok 0
- Tasman Region (NZL) [40311993B18940272977460] — rerate pairs 0/6, ok 0
- Wellington Region (NZL) [40311993B14632257030086] — rerate pairs 0/6, ok 0
- Punjab (PAK) [70912109B12169979015230] — rerate pairs 0/6, ok 0
- CAR (PHL) [36201628B92932511992503] — rerate pairs 0/6, ok 0
- Eastern Visayas (PHL) [36201628B29919658129037] — rerate pairs 0/6, ok 0
- Mimaropa (PHL) [36201628B45254163682963] — rerate pairs 0/6, ok 0
- Koror (PLW) [51375826B25708098730444] — rerate pairs 0/6, ok 0
- Sonsorol (PLW) [51375826B80300454073965] — rerate pairs 0/6, ok 0
- Autonomous Region of Bougainville (PNG) [602756B50041453479655] — rerate pairs 0/6, ok 0
- East New Britain Province (PNG) [602756B6474807440256] — rerate pairs 0/6, ok 0
- East Sepik Province (PNG) [602756B46774983793805] — rerate pairs 0/6, ok 0
- Manus Province (PNG) [602756B50944045415739] — rerate pairs 0/6, ok 0
- New Ireland Province (PNG) [602756B43496843486474] — rerate pairs 0/6, ok 0
- Kuyavian-Pomeranian Voivodeship (POL) [17162690B37876665907262] — rerate pairs 0/6, ok 0
- Lower Silesian Voivodeship (POL) [17162690B9130125042960] — rerate pairs 0/6, ok 0
- Opole Voivodeship (POL) [17162690B67719337891950] — rerate pairs 0/6, ok 0
- AVEIRO (PRT) [24955722B60132865756536] — rerate pairs 0/6, ok 0
- RegiÃ£o AutÃ³noma da Madeira (PRT) [24955722B94024055587671] — rerate pairs 0/6, ok 0
- VIANA DO CASTELO (PRT) [24955722B13525102878781] — rerate pairs 0/6, ok 0
- ALTO PARANA (PRY) [63826900B70318852287741] — rerate pairs 0/6, ok 0
- MISIONES (PRY) [63826900B67002830619694] — rerate pairs 0/6, ok 0
- SAN PEDRO (PRY) [63826900B6371140935910] — rerate pairs 0/6, ok 0
- Al Daayen (QAT) [59647477B54758693261255] — rerate pairs 0/6, ok 0
- Al Rayyan (QAT) [59647477B98611324208127] — rerate pairs 0/6, ok 0
- Réunion (REU) [SYN-REU] — rerate pairs 0/6, ok 0
- ARGES (ROU) [36066543B53231297119391] — rerate pairs 0/6, ok 0
- BACAU (ROU) [36066543B58663638147212] — rerate pairs 0/6, ok 0
- BUCURESTI (ROU) [36066543B11747992440272] — rerate pairs 0/6, ok 0
- CALARASI (ROU) [36066543B5722188715477] — rerate pairs 0/6, ok 0
- HUNEDOARA (ROU) [36066543B15225072959052] — rerate pairs 0/6, ok 0
- IALOMITA (ROU) [36066543B9514402375092] — rerate pairs 0/6, ok 0
- IASI (ROU) [36066543B68152190067022] — rerate pairs 0/6, ok 0
- ILFOV (ROU) [36066543B58098055223766] — rerate pairs 0/6, ok 0
- MARAMURES (ROU) [36066543B51562338382257] — rerate pairs 0/6, ok 0
- MURES (ROU) [36066543B31003852704017] — rerate pairs 0/6, ok 0
- OLT (ROU) [36066543B87560711020488] — rerate pairs 0/6, ok 0
- PRAHOVA (ROU) [36066543B96905451171357] — rerate pairs 0/6, ok 0
- SALAJ (ROU) [36066543B8882897274660] — rerate pairs 0/6, ok 0
- VRANCEA (ROU) [36066543B45061076601041] — rerate pairs 0/6, ok 0
- Kirov Oblast (RUS) [28173009B31225333555943] — rerate pairs 0/6, ok 0
- Nizhny Novgorod Oblast (RUS) [28173009B18259284234443] — rerate pairs 0/6, ok 0
- Tomsk Oblast (RUS) [28173009B26811060113320] — rerate pairs 0/6, ok 0
- Vladimir Oblast (RUS) [28173009B91128253561055] — rerate pairs 0/6, ok 0
- Southern Province (RWA) [91480417B18399648061901] — rerate pairs 0/6, ok 0
- River Nile (SDN) [86620642B58839150544065] — rerate pairs 0/6, ok 0
- EAST REGION (SGP) [49756563B91384122076896] — rerate pairs 0/6, ok 0
- NORTH-EAST REGION (SGP) [49756563B55738899153180] — rerate pairs 0/6, ok 0
- Guadalcanal (SLB) [17018030B21058058503942] — rerate pairs 0/6, ok 0
- Rennell and Bellona (SLB) [17018030B84591335552725] — rerate pairs 0/6, ok 0
- Northern (SLE) [38320839B67217096191525] — rerate pairs 0/6, ok 0
- Southern (SLE) [38320839B10533035746056] — rerate pairs 0/6, ok 0
- Domagnano (SMR) [276375B27851101452101] — rerate pairs 0/6, ok 0
- Serravalle (SMR) [276375B76751821521009] — rerate pairs 0/6, ok 0
- Northern Bahr el Ghazal (SSD) [48771326B49579010016854] — rerate pairs 0/6, ok 0
- Commewijne (SUR) [93550828B58991910935434] — rerate pairs 0/6, ok 0
- Coronie (SUR) [93550828B7327447609620] — rerate pairs 0/6, ok 0
- Para (SUR) [93550828B25693187591601] — rerate pairs 0/6, ok 0
- Region of Bratislava (SVK) [25762395B46801803338249] — rerate pairs 0/6, ok 0
- Jämtlands län (SWE) [68755315B77555777280839] — rerate pairs 0/6, ok 0
- Jönköpings län (SWE) [68755315B59709318110176] — rerate pairs 0/6, ok 0
- Västmanlands län (SWE) [68755315B7109819079053] — rerate pairs 0/6, ok 0
- Västra Götalands län (SWE) [68755315B39536810599908] — rerate pairs 0/6, ok 0
- Anse Royal (SYC) [4304713B89376585633127] — rerate pairs 0/6, ok 0
- Baie Saint (SYC) [4304713B68430641477456] — rerate pairs 0/6, ok 0
- Bel Ombre (SYC) [4304713B26716977032117] — rerate pairs 0/6, ok 0
- Mont Buxto (SYC) [4304713B48375430986897] — rerate pairs 0/6, ok 0
- Plaisance (SYC) [4304713B73485441343177] — rerate pairs 0/6, ok 0
- Pointe La (SYC) [4304713B83277674209167] — rerate pairs 0/6, ok 0
- Amnat Charoen Province (THA) [36821470B2573550131326] — rerate pairs 0/6, ok 0
- Buri Ram Province (THA) [36821470B4901960309299] — rerate pairs 0/6, ok 0
- Chachoengsao Province (THA) [36821470B91271468807469] — rerate pairs 0/6, ok 0
- Chai Nat Province (THA) [36821470B25586803673597] — rerate pairs 0/6, ok 0
- Chiang Mai Province (THA) [36821470B31171150995182] — rerate pairs 0/6, ok 0
- Chiang Rai Province (THA) [36821470B41943429581493] — rerate pairs 0/6, ok 0
- Chon Buri Province (THA) [36821470B74825096412992] — rerate pairs 0/6, ok 0
- Chumphon Province (THA) [36821470B15538290209832] — rerate pairs 0/6, ok 0
- Kanchanaburi Province (THA) [36821470B15979952926255] — rerate pairs 0/6, ok 0
- Krabi Province (THA) [36821470B15753947122052] — rerate pairs 0/6, ok 0
- Lampang Province (THA) [36821470B50506304331769] — rerate pairs 0/6, ok 0
- Lamphun Province (THA) [36821470B42817227172980] — rerate pairs 0/6, ok 0
- Lopburi Province (THA) [36821470B25269958791686] — rerate pairs 0/6, ok 0
- Maha Sarakham Province (THA) [36821470B32359336681268] — rerate pairs 0/6, ok 0
- Mukdahan Province (THA) [36821470B23119655123949] — rerate pairs 0/6, ok 0
- Nan Province (THA) [36821470B5914712447243] — rerate pairs 0/6, ok 0
- Nong Bua Lam Phu Province (THA) [36821470B48254980905782] — rerate pairs 0/6, ok 0
- Nong Khai Province (THA) [36821470B10823236588148] — rerate pairs 0/6, ok 0
- Phetchabun Province (THA) [36821470B55463016005684] — rerate pairs 0/6, ok 0
- Phetchaburi Province (THA) [36821470B90667358259218] — rerate pairs 0/6, ok 0
- Phra Nakhon Si Ayutthaya Province (THA) [36821470B14521381139968] — rerate pairs 0/6, ok 0
- Phrae Province (THA) [36821470B82770800477257] — rerate pairs 0/6, ok 0
- Phuket Province (THA) [36821470B89498504013794] — rerate pairs 0/6, ok 0
- Ratchaburi Province (THA) [36821470B93544771177010] — rerate pairs 0/6, ok 0
- Sakon Nakhon Province (THA) [36821470B62746704581928] — rerate pairs 0/6, ok 0
- Samut Songkhram Province (THA) [36821470B82153023326894] — rerate pairs 0/6, ok 0
- Satun Province (THA) [36821470B18098062997541] — rerate pairs 0/6, ok 0
- Sukhothai Province (THA) [36821470B85895478064474] — rerate pairs 0/6, ok 0
- Suphan Buri Province (THA) [36821470B33883534921707] — rerate pairs 0/6, ok 0
- Surin Province (THA) [36821470B33660676013176] — rerate pairs 0/6, ok 0
- Tak Province (THA) [36821470B1341269906223] — rerate pairs 0/6, ok 0
- Trat Province (THA) [36821470B56570402043943] — rerate pairs 0/6, ok 0
- Ubon Ratchathani Province (THA) [36821470B8778739097958] — rerate pairs 0/6, ok 0
- Uttaradit Province (THA) [36821470B55067065784454] — rerate pairs 0/6, ok 0
- Dushanbe (TJK) [86453995B94288483398487] — rerate pairs 0/6, ok 0
- Couva-Tabaquite-Talparo (TTO) [22272344B56641681440639] — rerate pairs 0/6, ok 0
- Bizerte (TUN) [13205935B29646166511918] — rerate pairs 0/6, ok 0
- Béja (TUN) [13205935B67114336122672] — rerate pairs 0/6, ok 0
- Manouba (TUN) [13205935B47286197858453] — rerate pairs 0/6, ok 0
- Sidi Bouzid (TUN) [13205935B988461082754] — rerate pairs 0/6, ok 0
- Afyonkarahisar (TUR) [25984515B26209284550223] — rerate pairs 0/6, ok 0
- Ankara (TUR) [25984515B47806653651907] — rerate pairs 0/6, ok 0
- Düzce (TUR) [25984515B87415935832289] — rerate pairs 0/6, ok 0
- Elazığ (TUR) [25984515B73855241915553] — rerate pairs 0/6, ok 0
- Eskişehir (TUR) [25984515B12971548112787] — rerate pairs 0/6, ok 0
- Kahramanmaraş (TUR) [25984515B58862484177861] — rerate pairs 0/6, ok 0
- Kayseri (TUR) [25984515B43172796860329] — rerate pairs 0/6, ok 0
- Kırıkkale (TUR) [25984515B11362042972294] — rerate pairs 0/6, ok 0
- Mardin (TUR) [25984515B30119007363221] — rerate pairs 0/6, ok 0
- Mersin (TUR) [25984515B33535290178113] — rerate pairs 0/6, ok 0
- Niğde (TUR) [25984515B59741408878569] — rerate pairs 0/6, ok 0
- Ordu (TUR) [25984515B15602000155844] — rerate pairs 0/6, ok 0
- Samsun (TUR) [25984515B31080883995775] — rerate pairs 0/6, ok 0
- Siirt (TUR) [25984515B34503670046284] — rerate pairs 0/6, ok 0
- Tokat (TUR) [25984515B20532508270601] — rerate pairs 0/6, ok 0
- Tunceli (TUR) [25984515B47484816256121] — rerate pairs 0/6, ok 0
- Çankırı (TUR) [25984515B3524648625362] — rerate pairs 0/6, ok 0
- İstanbul (TUR) [25984515B18786507826220] — rerate pairs 0/6, ok 0
- Changhua County (TWN) [90331920B38323674923848] — rerate pairs 0/6, ok 0
- Chiayi (TWN) [90331920B90000183725132] — rerate pairs 0/6, ok 0
- Tainan (TWN) [90331920B36822921189496] — rerate pairs 0/6, ok 0
- Yunlin County (TWN) [90331920B31004800433386] — rerate pairs 0/6, ok 0
- Dar es Salaam (TZA) [36957248B2633782293100] — rerate pairs 0/6, ok 0
- Mbeya (TZA) [36957248B75876472342648] — rerate pairs 0/6, ok 0
- Simiyu (TZA) [36957248B66492463379082] — rerate pairs 0/6, ok 0
- Tanga (TZA) [36957248B96174950507772] — rerate pairs 0/6, ok 0
- Northern Region (UGA) [17295835B80141219017784] — rerate pairs 0/6, ok 0
- Kirovohrad Oblast (UKR) [14850775B64193679462794] — rerate pairs 0/6, ok 0
- Zhytomyr Oblast (UKR) [14850775B79197734087513] — rerate pairs 0/6, ok 0
- Colonia (URY) [27058087B79494286721501] — rerate pairs 0/6, ok 0
- Río Negro (URY) [27058087B51576366641273] — rerate pairs 0/6, ok 0
- Alabama (USA) [66186276B98021244841737] — rerate pairs 0/6, ok 0
- Iowa (USA) [66186276B63937528568220] — rerate pairs 0/6, ok 0
- Mississippi (USA) [66186276B69138566591314] — rerate pairs 0/6, ok 0
- South Carolina (USA) [66186276B79689460185872] — rerate pairs 0/6, ok 0
- Texas (USA) [66186276B29106115751815] — rerate pairs 0/6, ok 0
- Utah (USA) [66186276B31593004124297] — rerate pairs 0/6, ok 0
- Saint David (VCT) [94954027B75488374461778] — rerate pairs 0/6, ok 0
- Distrito Capital (VEN) [42786344B65702840901799] — rerate pairs 0/6, ok 0
- Bắc Ninh (VNM) [63759600B40382966221261] — rerate pairs 0/6, ok 0
- Côn Đảo (VNM) [63759600B5991530625500] — rerate pairs 0/6, ok 0
- Hà Nam (VNM) [63759600B38291039937725] — rerate pairs 0/6, ok 0
- Hòa Bình (VNM) [63759600B96462676465033] — rerate pairs 0/6, ok 0
- Hải Dương (VNM) [63759600B6612369570330] — rerate pairs 0/6, ok 0
- Quảng Ninh (VNM) [63759600B48704001246073] — rerate pairs 0/6, ok 0
- Quảng Trị (VNM) [63759600B21465540527765] — rerate pairs 0/6, ok 0
- Thái Bình (VNM) [63759600B57830284065529] — rerate pairs 0/6, ok 0
- Vĩnh Phúc (VNM) [63759600B34367175145761] — rerate pairs 0/6, ok 0
- Yên Bái (VNM) [63759600B52601599488063] — rerate pairs 0/6, ok 0
- Northern (ZMB) [6923714B80596734375081] — rerate pairs 0/6, ok 0
- Manicaland (ZWE) [88200057B32763847551562] — rerate pairs 0/6, ok 0
Commit: see git log (CASCADE-2 ADM1 data commit; this report amendment
is committed with it — hash recorded in the follow-up Report line).

## CASCADE-2 ADM1 follow-up amendment — 436-unit rerate continuation (2026-12-18, cap-stopped partial deploy)

Follow-up to the CASCADE-2 amendment above (commit `ec0bcb47`). Scope
ONLY the 436 cascade-2-written ADM1 units that remained rerate-partial/
unstarted at that commit (435 at 0/6 pairs + Saint John
[18249212B15509533795694] partial 5/6), including Andhra Pradesh. The
356 finals synced in `ec0bcb47` were not rerun; the 410 cascade
rejected/gap_no_json units were not processed in this phase; country
scope untouched. Resume via the existing `CASCADE2`/`RERATE2` ADM1
rerate path (`RERATE2=1 python3 -u dossier_quality_rerate.py adm1`,
setsid pid 4067169, adopted without duplication; log
`runs/rerate2-adm1-followup436-v2.log`), fresh-session $10 cap
(`MAX_USD_RERATE`), completed triples skipped, frozen partners from
`runs/dossier-quality-rerate-adm1-20261130/frozen-presync.json`.
Pre-follow-up state backed up as
`*.before-followup436.json` (aggregate, manifest, pair-history).

### Rerate (clean stop, fresh cap)

- Preflight: `changed_units=792 schedule_calls=4742`, resuming 2135
  done / 2607 remaining — exactly the 436-unit scope (+ Saint John's
  last pair).
- Clean stop by fresh $10 session cap (not completion): adopted
  aggregate `analysis/dossier_quality_rerate_adm1_cascade2.json`
  4,189 iterations of 4,742 scheduled (553 remaining call slots) —
  ok 3,657 / rejected 532 / transport_failure 0 (TF=0 verified in
  the adopted aggregate; no strip/rerun needed).
- Session spend $10.0041 (`total_usd` 20.00556433630; stopped=
  MAX_USD_RERATE 10.00 (fresh cap) reached at session spend
  10.00412112980, cumulative 20.00556433630). Follow-up session:
  2,054 calls (ok 1,790 / rejected 264 / TF 0).
- Per-unit: 792 scheduled, 699 fully rerated, 93 partial/uncovered.
  Of the 436-unit follow-up scope, 343 newly fully rerated; 93 remain
  uncovered (92 at 0/6 + Amman 5/6, named below). Saint John
  [18249212B15509533795694] completed 6/6 (ok 6) in this follow-up.
- Andhra Pradesh [1811400B84418948762846]: FULLY RERATED and synced —
  6/6 pairs (ok 5), seed_previous_final 0.504649 → rerate_final
  0.52538898432, cost_usd 0.034349074.

### Sync / cumulative

- Synced: 343 new ADM1 finals to data/admin1.json (score =
  iterativeScore = rerate_final, band re-derived, provenance
  source `dossier-quality-rerate-adm1-cascade2-20261130`). Only the
  343 newly-complete units changed; Amman (5/6) and the 92 at 0/6
  keep previous finals. No previously-synced final changed.
- Cumulative fully rerated ADM1: 1,708 + 343 = 2,051 of 3,241 ADM1
  units (cascade lineage: 2,051 of 2,554 flagged; 503 of the 1,202
  cascade-2 scope remain uncovered — 410 cascade rejected/gap + 93
  rerate-partial, the latter named below; the 410 remain as listed
  in the CASCADE-2 amendment above).

### Cost (this follow-up)

- Rerate follow-up session $10.0041 (cumulative cascade-2 ADM1 rerate
  $20.0056). No cascade/leak-repair spend in this phase.

### Build / tests / deploy

- tools/build_data.py → OK (233 countries, 3241 admin1 units).
- Standard suite: 40 passed. test_harness.py: 83 passed.
- Cache: v=20261130k → v=20261130l (js/app.js, index.html).
- Credential gate on staged diff and auto-deploy: see commit log.
- Pre-commit HEAD `ec0bcb47` == origin/main `ec0bcb47`; deploy commit
  is HEAD after push (see git log).
- Unrelated dirty/untracked nondossier-muse files left untouched and
  uncommitted.

### Still uncovered by name — rerate partial/unstarted (93)

- Bamyan (AFG) [12653393B40451261903281] — rerate pairs 0/6, ok 0
- New South Wales (AUS) [82085004B21656044714531] — rerate pairs 0/6, ok 0
- Steiermark (AUT) [97560089B87855108402029] — rerate pairs 0/6, ok 0
- Centre-Est (BFA) [92566538B37033565003987] — rerate pairs 0/6, ok 0
- Chittagong (BGD) [32408957B94023193097291] — rerate pairs 0/6, ok 0
- Kyustendil (BGR) [22928101B44341321223640] — rerate pairs 0/6, ok 0
- Ruse (BGR) [22928101B77314555344177] — rerate pairs 0/6, ok 0
- Northern Governorate (BHR) [46075475B93510634474911] — rerate pairs 0/6, ok 0
- Berry Islands (BHS) [57655419B63031142172255] — rerate pairs 0/6, ok 0
- Brčko District (BIH) [54001226B82378099338701] — rerate pairs 0/6, ok 0
- Federation of Bosnia and Herzegovina (BIH) [54001226B17629474923252] — rerate pairs 0/6, ok 0
- Saint Michael (BRB) [18249212B34902747010981] — rerate pairs 0/6, ok 0
- Glarus (CHE) [70761945B11753136967749] — rerate pairs 0/6, ok 0
- Shanxi Province (CHN) [43563684B34303967365755] — rerate pairs 0/6, ok 0
- Lualaba (COD) [28894549B83017556697567] — rerate pairs 0/6, ok 0
- Brazzaville (COG) [67827341B64489104323901] — rerate pairs 0/6, ok 0
- Kouilou (COG) [67827341B19376310286278] — rerate pairs 0/6, ok 0
- Moheli (COM) [22816118B12510721755829] — rerate pairs 0/6, ok 0
- Paphos (CYP) [96831152B51101341403775] — rerate pairs 0/6, ok 0
- Hiiu maakond (EST) [21999144B58024703537367] — rerate pairs 0/6, ok 0
- Jõgeva maakond (EST) [21999144B65964655866417] — rerate pairs 0/6, ok 0
- Põlva maakond (EST) [21999144B96472367616426] — rerate pairs 0/6, ok 0
- SNNPR (ETH) [75662566B72302855928957] — rerate pairs 0/6, ok 0
- Finland Proper (FIN) [49019192B17994066114322] — rerate pairs 0/6, ok 0
- Provence-Alpes-Côte d'Azur (FRA) [19338628B95725112529620] — rerate pairs 0/6, ok 0
- Samegrelo-Zemo Svaneti (GEO) [13066534B80116330304733] — rerate pairs 0/6, ok 0
- Qeqertalik (GRL) [42512837B82481266018751] — rerate pairs 0/6, ok 0
- Jutiapa (GTM) [53557124B49951428420175] — rerate pairs 0/6, ok 0
- Demerara-Mahaica (GUY) [73500413B28210658685043] — rerate pairs 0/6, ok 0
- Upper Demerara-Berbice (GUY) [73500413B72922726177356] — rerate pairs 0/6, ok 0
- Lempira (HND) [10453824B36949426591135] — rerate pairs 0/6, ok 0
- Csongrád-Csanád (HUN) [22733592B44371380589399] — rerate pairs 0/6, ok 0
- Gorontalo (IDN) [65028918B94020759558104] — rerate pairs 0/6, ok 0
- Andaman and Nicobar Islands (IND) [1811400B21325138943523] — rerate pairs 0/6, ok 0
- Odisha (IND) [1811400B82358585030651] — rerate pairs 0/6, ok 0
- Ardabil (IRN) [17685810B90918579754309] — rerate pairs 0/6, ok 0
- Bushehr (IRN) [17685810B83340129779815] — rerate pairs 0/6, ok 0
- Mazandaran (IRN) [17685810B76974127550435] — rerate pairs 0/6, ok 0
- Mazandaran (IRN) [17685810B10287014873220] — rerate pairs 0/6, ok 0
- West Azerbaijan (IRN) [17685810B23440170667410] — rerate pairs 0/6, ok 0
- Northeastern Region (ISL) [53860390B58519509441334] — rerate pairs 0/6, ok 0
- Western Region (ISL) [53860390B73804128945228] — rerate pairs 0/6, ok 0
- Amman (JOR) [50493656B53844896346683] — rerate pairs 5/6, ok 5
- Madaba (JOR) [50493656B40052368003294] — rerate pairs 0/6, ok 0
- Kakamega (KEN) [32016919B72187572718143] — rerate pairs 0/6, ok 0
- Trans Nzoia (KEN) [32016919B1149170155930] — rerate pairs 0/6, ok 0
- Vihiga (KEN) [32016919B20488296424250] — rerate pairs 0/6, ok 0
- Laborie (LCA) [63095687B42817258586373] — rerate pairs 0/6, ok 0
- Uva Province (LKA) [99731895B77537271836321] — rerate pairs 0/6, ok 0
- Taurage County (LTU) [39236102B1026114868474] — rerate pairs 0/6, ok 0
- Salaspils novads (LVA) [71098776B26557032040822] — rerate pairs 0/6, ok 0
- Saulkrastu novads (LVA) [71098776B45130970792207] — rerate pairs 0/6, ok 0
- Ventspils (LVA) [71098776B54416336216712] — rerate pairs 0/6, ok 0
- Haa Dhaalu (MDV) [51498476B19903504900827] — rerate pairs 0/6, ok 0
- Tillaberi (NER) [87150794B24708462658640] — rerate pairs 0/6, ok 0
- Oyo (NGA) [27671186B56513237316251] — rerate pairs 0/6, ok 0
- Rio San Juan (NIC) [94367503B51750357600402] — rerate pairs 0/6, ok 0
- Wellington Region (NZL) [40311993B14632257030086] — rerate pairs 0/6, ok 0
- Punjab (PAK) [70912109B12169979015230] — rerate pairs 0/6, ok 0
- Mimaropa (PHL) [36201628B45254163682963] — rerate pairs 0/6, ok 0
- Kuyavian-Pomeranian Voivodeship (POL) [17162690B37876665907262] — rerate pairs 0/6, ok 0
- Opole Voivodeship (POL) [17162690B67719337891950] — rerate pairs 0/6, ok 0
- RegiÃ£o AutÃ³noma da Madeira (PRT) [24955722B94024055587671] — rerate pairs 0/6, ok 0
- Al Daayen (QAT) [59647477B54758693261255] — rerate pairs 0/6, ok 0
- Al Rayyan (QAT) [59647477B98611324208127] — rerate pairs 0/6, ok 0
- ARGES (ROU) [36066543B53231297119391] — rerate pairs 0/6, ok 0
- HUNEDOARA (ROU) [36066543B15225072959052] — rerate pairs 0/6, ok 0
- IASI (ROU) [36066543B68152190067022] — rerate pairs 0/6, ok 0
- Nizhny Novgorod Oblast (RUS) [28173009B18259284234443] — rerate pairs 0/6, ok 0
- Vladimir Oblast (RUS) [28173009B91128253561055] — rerate pairs 0/6, ok 0
- Southern (SLE) [38320839B10533035746056] — rerate pairs 0/6, ok 0
- Domagnano (SMR) [276375B27851101452101] — rerate pairs 0/6, ok 0
- Serravalle (SMR) [276375B76751821521009] — rerate pairs 0/6, ok 0
- Jämtlands län (SWE) [68755315B77555777280839] — rerate pairs 0/6, ok 0
- Västmanlands län (SWE) [68755315B7109819079053] — rerate pairs 0/6, ok 0
- Bel Ombre (SYC) [4304713B26716977032117] — rerate pairs 0/6, ok 0
- Mont Buxto (SYC) [4304713B48375430986897] — rerate pairs 0/6, ok 0
- Plaisance (SYC) [4304713B73485441343177] — rerate pairs 0/6, ok 0
- Pointe La (SYC) [4304713B83277674209167] — rerate pairs 0/6, ok 0
- Buri Ram Province (THA) [36821470B4901960309299] — rerate pairs 0/6, ok 0
- Chiang Mai Province (THA) [36821470B31171150995182] — rerate pairs 0/6, ok 0
- Phuket Province (THA) [36821470B89498504013794] — rerate pairs 0/6, ok 0
- Dushanbe (TJK) [86453995B94288483398487] — rerate pairs 0/6, ok 0
- Bizerte (TUN) [13205935B29646166511918] — rerate pairs 0/6, ok 0
- Mersin (TUR) [25984515B33535290178113] — rerate pairs 0/6, ok 0
- Tokat (TUR) [25984515B20532508270601] — rerate pairs 0/6, ok 0
- Kirovohrad Oblast (UKR) [14850775B64193679462794] — rerate pairs 0/6, ok 0
- Zhytomyr Oblast (UKR) [14850775B79197734087513] — rerate pairs 0/6, ok 0
- South Carolina (USA) [66186276B79689460185872] — rerate pairs 0/6, ok 0
- Bắc Ninh (VNM) [63759600B40382966221261] — rerate pairs 0/6, ok 0
- Côn Đảo (VNM) [63759600B5991530625500] — rerate pairs 0/6, ok 0
- Hà Nam (VNM) [63759600B38291039937725] — rerate pairs 0/6, ok 0
- Vĩnh Phúc (VNM) [63759600B34367175145761] — rerate pairs 0/6, ok 0

Commit: see git log (CASCADE-2 ADM1 follow-up data commit; this report amendment is committed with it — hash recorded in the follow-up Report line).

## CASCADE-2 ADM1 final amendment — 93-unit rerate completion (2026-12-18, completed)

Final follow-up to the 436-unit amendment above (commit `c9817502`).
Scope ONLY the 93 written-but-not-fully-rerated ADM1 units remaining
at that commit (Amman [50493656B53844896346683] 5/6 + 92 units at
0/6, named in `rerate_uncovered` of
`research/dossier-quality-manifest-adm1-cascade2.json`). The 699
already-synced finals were not rerun; the 410 cascade rejected/
gap_no_json units were not processed in this phase; country scope
untouched. Resume via the existing `RERATE2` ADM1 rerate path
(`RERATE2=1 python3 -u dossier_quality_rerate.py adm1`, setsid
pid 1212247, no pre-existing pid found/duplicated; log
`runs/rerate2-adm1-followup93.log`), fresh-session $10 cap
(`MAX_USD_RERATE`), completed triples skipped, frozen partners from
`runs/dossier-quality-rerate-adm1-20261130/frozen-presync.json`.

### Rerate (clean completion)

- Preflight: `changed_units=792 schedule_calls=4742`, resuming 4189
  done / 553 remaining — exactly the 93-unit scope (incl. Amman's
  final pair; excl. the 699 synced, the 410 cascade rejected/gap
  units, and all country scope).
- Clean completion (not cap-stopped): adopted aggregate
  `analysis/dossier_quality_rerate_adm1_cascade2.json` 4,742/4,742
  iterations — ok 4,131 / rejected 611 / transport_failure 0
  (TF=0 verified in the adopted aggregate; no strip/rerun needed;
  `stopped` = null).
- Session spend $2.6505 (cumulative cascade-2 ADM1 rerate
  `total_usd` 22.65604194750; prior cumulative 20.00556433630).
  This follow-up session: 553 calls (ok 474 / rejected 79 / TF 0).
- Per-unit: 792 scheduled, 792 fully rerated, 0 uncovered in the
  cascade-2 rerate scope. All 93 newly fully rerated in this pass.

### Sync / cumulative

- Synced: the 93 new ADM1 finals to data/admin1.json (score =
  iterativeScore = rerate_final, band re-derived, provenance
  source `dossier-quality-rerate-adm1-cascade2-20261130` with
  frozen partners). No previously-synced final changed.
- Cascade-2 written fully rerated: 699 + 93 = 792/792.
- Amman (JOR) [50493656B53844896346683]: COMPLETED 6/6 (ok 6) —
  final pair ok in this session (first call, iteration 4190 vs
  Irbid); seed_previous_final 0.314693 → rerate_final
  0.343646881792 (cost_usd 0.031849944).
- Cumulative fully rerated ADM1: 2,051 + 93 = 2,144 of 3,241 ADM1
  units (cascade lineage: 2,144 of 2,554 flagged). Cascade-2 scope
  still uncovered: 410 rejected/gap_no_json units (397 rejected +
  13 gap_no_json in the cascade-2 manifest), untouched in this
  phase.

### Build / tests / deploy

- tools/build_data.py → OK (233 countries, 3241 admin1 units).
- Standard suite: 40 passed. test_harness.py: 83 passed.
- Cache: v=20261130l → v=20261130m (js/app.js, index.html).
- Credential gate on staged diff and auto-deploy: see commit log.
- Pre-commit HEAD `c9817502` == origin/main `c9817502`; deploy commit
  is HEAD after push (see git log).
- Unrelated dirty/untracked nondossier-muse files and
  `*.before-followup436.json` backups left untouched/uncommitted.

Commit: see git log (CASCADE-2 ADM1 final data commit; this report
amendment is committed with it — hash recorded in the follow-up
Report line).

## CASCADE-3 amendment — ADM1 scope, pass 1 partial deploy (2026-12-19, cap-stopped)

Third cascade pass over the 410 ADM1 units uncovered by CASCADE-2
(397 rejected + 13 gap_no_json), via `CASCADE3=1
dossier_quality_cascade.py adm1` into its own run dir/manifest
(`dossier-quality-cascade-adm1-cascade3-20261130` /
`research/dossier-quality-manifest-adm1-cascade3.json`); prior-pass
records untouched. Fresh cascade cap $10 was not approached; the
80 in-cascade leak_repair_remediated units are included in the
written set below.

### Cascade

- Attempted 410 — written 371, rejected 28, gap_no_json 11.
- Session/cumulative cascade spend: $0.8450 (`cascade3_total_usd`
  0.8450454656, `cascade3_stopped=None`), incl. leak_repair_remediated
  $0.0510 (80 units). Rejected: 25 pre_gate + Kirinyaga [32016919B58720683486854]
  and Saint John Figtree [52472329B19766585583682]
  (blind_gate_repair_failed) + Delta Amacuro [42786344B20573203446638]
  (blind_gate_post_repair). Gap_no_json units are listed by name in
  the final amendment below (39 rejected/gap total).

### Leak preflight / repair (newly written, before rerate)

- Rendered-dossier gate (chrome-stripped `find_identity_leaks` +
  `assert_user_text_clean`) on all 371 written ADM1 dossiers (plus
  all 1,057 focal+partner dossiers in the rerate schedule): 368 ADM1
  written clean; 3 failing on user_text_not_clean only — Dubasari
  [25212430B37177221829666], Floresti [25212430B38040597710669],
  Soldanesti [25212430B52468939139965] — all via the parent MDA
  country framework (numeric social-distance value 5.7 in MDA's
  blindSummary/blindSourceSummaries; the same defect flagged the
  MDA country focal). Repaired once at the MDA country record via
  the existing numeric-rewrite lane (see all-countries-rerun-report
  CASCADE-3 amendment): all 3 ADM1 dossiers, the MDA country dossier,
  and the 6 other MDA sibling partner dossiers then re-verified
  clean (0 leaks). Shared repair cost $0.0010. Scores untouched.
  Post-repair preflight: 371/371 ADM1 written clean, 382/382 written
  (country+ADM1) clean.

### Rerate pass 1

- `RERATE3=1 dossier_quality_rerate.py adm1` (setsid pid 111521, own
  run dir/aggregate `analysis/dossier_quality_rerate_adm1_cascade3.json`,
  frozen pre-sync seeds/partners from
  `runs/dossier-quality-rerate-adm1-20261130/frozen-presync.json`,
  fresh $10 cap; log `runs/rerate3-adm1.log`): preflight
  `changed_units=371 schedule_calls=2212` — exactly the
  CASCADE-3-written ADM1 scope (excludes the 792 CASCADE-2 written
  already rerated, the 39 CASCADE-3 rejected/gap units, and all
  country scope). 2,212 calls scheduled (371 focals; singleton-parent
  units fewer partners).
- Cap-stopped cleanly (not completion) at iteration 2,181 of 2,212
  (31 call slots remaining) — ok 1,900 / rejected 281 /
  transport_failure 0 (TF=0 verified in the adopted aggregate; no
  strip/rerun needed).
- Session spend $10.0022 (`total_usd` 10.00221997180; stopped=
  MAX_USD_RERATE 10.00 (fresh cap)). Per-unit: 371 scheduled, 365
  fully rerated, 6 partial/uncovered (named below; completed in the
  fresh-cap follow-up pass deployed next).

### Sync / cumulative (pass 1)

- Synced: 365 new ADM1 finals to data/admin1.json (score =
  iterativeScore = rerate_final, band re-derived, provenance
  source `dossier-quality-rerate-adm1-cascade3-20261130`). Partial
  units keep previous finals.
- Cumulative fully rerated ADM1: 2,144 + 365 = 2,509 of 3,241 units
  (cascade lineage: 2,509 of 2,554 flagged). Expected 2,515/3,241
  once the 6 pass-1 remainder units complete in the follow-up pass.

### Cost (ADM1 scope this pass)

- Cascade $0.8450 + leak repair $0.0010 (shared with country scope) +
  rerate pass 1 $10.0022 = $10.8482 (rerate at its fresh $10 cap).

### Build / tests / deploy (pass 1)

- tools/build_data.py → OK (233 countries, 3241 admin1 units).
- Standard suite: 40 passed. test_harness.py: 83 passed.
  test_cascade3_gate.py: 11 passed.
- Cache: v=20261130n → v=20261130o (js/app.js, index.html).
- Credential gate on staged diff: clean (no key material).

### Still uncovered after pass 1 — rerate remainder (6)

- NORTH REGION (SGP) [49756563B73572011151336] — rerate pairs 5/6, ok 4
- Cayo (BLZ) [66346737B25506523624111] — rerate pairs 0/6, ok 0
- Copán (HND) [10453824B73363653217090] — rerate pairs 0/6, ok 0
- Mwanza (TZA) [36957248B97200142584881] — rerate pairs 0/6, ok 0
- Long Island (BHS) [57655419B2318826838910] — rerate pairs 0/6, ok 0
- Erzincan (TUR) [25984515B21238382887484] — rerate pairs 0/6, ok 0

The 39 CASCADE-3 rejected/gap_no_json units remain uncovered by name
in the final amendment below (listed there).

Commit: see git log (CASCADE-3 ADM1 pass-1 data commit; this report
amendment is committed with it — hash recorded in the follow-up
Report line).

## CASCADE-3 ADM1 final amendment — 371 written fully rerated (2026-12-19, completed)

Final amendment to the CASCADE-3 ADM1 pass-1 partial deploy above
(commit `c1fba46f`). Cascade: attempted 410 — written 371, rejected
28, gap_no_json 11 (cascade spend $0.8450 incl. 80
leak_repair_remediated $0.0510; rejected = 25 pre_gate + Kirinyaga
[32016919B58720683486854] and Saint John Figtree
[52472329B19766585583682] blind_gate_repair_failed + Delta Amacuro
[42786344B20573203446638] blind_gate_post_repair). Leak preflight:
378/382 written dossiers clean on first pass (country+ADM1); the 4
failures (MDA country + Dubasari/Floresti/Soldanesti ADM1) shared one
numeric defect repaired via the existing numeric-rewrite lane
($0.0010, backup `analysis/leak_repair_cascade3_backup.json`);
post-repair 382/382 clean. Rerate (per-unit totals over both passes):
2,212 iterations — ok 1,930 / rejected 282 / transport_failure 0;
cumulative CASCADE-3 ADM1 rerate spend $10.1565 (`total_usd`
10.15647080680).

### Passes

- Pass 1 (pid 111521, `runs/rerate3-adm1.log`, fresh $10 cap):
  cap-stopped at 2,181/2,212 calls — ok 1,900 / rejected 281 / TF 0;
  session $10.0022; 365 finals synced (deploy `c1fba46f`, cache
  v=20261130o).
- Pass 2 (pid 1014629, `runs/rerate3-adm1-pass2.log`, fresh $10 cap,
  resume via completed-triple skip, frozen partners unchanged; no
  previously-synced final recomputed): 31 calls — ok 30 / rejected 1
  / TF 0; session $0.1543 (cumulative $10.15647080680); clean
  completion, stopped=None. The 6 pass-1 remainder units completed:
  NORTH REGION (SGP) 6/6 ok 5, Cayo (BLZ) 6/6 ok 6, Copán (HND) 6/6
  ok 5, Mwanza (TZA) 6/6 ok 6, Long Island (BHS) 6/6 ok 6,
  Erzincan (TUR) 6/6 ok 6.

### Sync / cumulative

- Synced pass 2: the 6 new ADM1 finals (only those 6 scores changed
  vs `c1fba46f`). CASCADE-3 written fully rerated: 365 + 6 = 371/371.
- Cumulative fully rerated ADM1: 2,144 + 371 = 2,515 of 3,241 units
  (cascade lineage: 2,515 of 2,554 flagged). Total finals synced in
  CASCADE-3: 11 country + 371 ADM1 = 382.

### Build / tests / deploy (pass 2)

- tools/build_data.py → OK (233 countries, 3241 admin1 units).
- Standard suite: 40 passed. test_harness.py: 83 passed.
  test_cascade3_gate.py: 11 passed.
- Cache: v=20261130o → v=20261130p (js/app.js, index.html).
- Credential gate on staged diff: clean (no key material).
- Pre-pass-2 state backed up as `*.before-pass2.json` (aggregate,
  manifest, pair-history), left uncommitted.

### Still uncovered by name — CASCADE-3 rejected/gap (39)

- Nuristan (AFG) [12653393B50755551382850] — cascade rejected
- San Fernando (TTO) [22272344B37363472324960] — cascade rejected
- BEJA (PRT) [24955722B69535494870966] — cascade rejected
- Obock (DJI) [25444519B8926294731251] — cascade rejected
- Kütahya (TUR) [25984515B47044460443496] — cascade gap_no_json
- Inhambane (MOZ) [27363107B61969177237563] — cascade rejected
- Kirinyaga (KEN) [32016919B58720683486854] — cascade rejected
- São Lourenço dos Órgãos (CPV) [35879248B32254847060203] — cascade rejected
- Prachin Buri Province (THA) [36821470B81436549800024] — cascade gap_no_json
- South Pemba (TZA) [36957248B25003810903493] — cascade rejected
- Zanzibar Urban/West (TZA) [36957248B66874645654546] — cascade gap_no_json
- Delta Amacuro (VEN) [42786344B20573203446638] — cascade rejected
- Anse Boile (SYC) [4304713B33324691861484] — cascade gap_no_json
- Taiwan Province (CHN) [43563684B32372453033755] — cascade rejected
- Shanghai Municipality (CHN) [43563684B32591653033375] — cascade gap_no_json
- Fukuoka Prefecture (JPN) [47310658B84955483384411] — cascade rejected
- Saitama (JPN) [47310658B92659408322453] — cascade rejected
- Tavastia Proper (FIN) [49019192B65986062820565] — cascade rejected
- Ngaraard (PLW) [51375826B48991434772650] — cascade rejected
- Raa (MDV) [51498476B18155918690693] — cascade rejected
- Saint John Figtree (KNA) [52472329B19766585583682] — cascade rejected
- Quetzaltenango (GTM) [53557124B53470403358651] — cascade rejected
- Eastern Highlands Province (PNG) [602756B92248307115505] — cascade rejected
- Shirak (ARM) [6114869B14983463018500] — cascade gap_no_json
- Ho Chi Minh (VNM) [63759600B80663352659785] — cascade gap_no_json
- Missouri (USA) [66186276B13694661525286] — cascade rejected
- Massachusetts (USA) [66186276B15934532614691] — cascade gap_no_json
- Stann Creek (BLZ) [66346737B48775360277934] — cascade rejected
- Cuvette (COG) [67827341B35635210457277] — cascade rejected
- Solothurn (CHE) [70761945B36749553910786] — cascade rejected
- Saint John (ATG) [74100532B54588500691901] — cascade gap_no_json
- Imbabura (ECU) [780006B18414364413556] — cascade rejected
- Cotopaxi (ECU) [780006B34708550650195] — cascade rejected
- Newfoundland and Labrador (CAN) [82249235B96958463903898] — cascade gap_no_json
- Provincia de Coclé (PAN) [82927092B90628020941788] — cascade rejected
- Syddanmark (DNK) [84455774B68755790009873] — cascade rejected
- Nordjylland (DNK) [84455774B84842167963849] — cascade rejected
- Cankuzo (BDI) [87207978B60812330206497] — cascade gap_no_json
- Sipaliwini (SUR) [93550828B83086528091097] — cascade rejected

Machine record: `research/dossier-quality-manifest-adm1-cascade3.json`
(28 rejected + 11 gap_no_json with per-unit problems/status).

Commit: see git log (CASCADE-3 ADM1 final data commit; this report
amendment is committed with it — hash recorded in the follow-up
Report line).

## CASCADE-4 amendment — ADM1 scope, justified subset (2026-12-19, completed)

Diagnosis first (`cascade4-remainder-diagnosis.md`): of the 39
CASCADE-3 remainders, only gap_no_json (11) and stage2_length_collapse
(18) have a rational retry basis — (a) stochastic parse failures
(tails show closed objects failing strict JSON parse, far below the
24,000-token cap), (b) collapses now addressed by a general numeric
length-target fix in `tools/consolidate_record.py:build_user` (the
model previously saw only 600 chars of the existing summary and could
not gauge the floor rule 4b(a) required). True-leak gate failures
(3) and stage-1 prose-validator failures (7 ADM1) were excluded by
design; regeneration there would reproduce systematic failures.

- Generation (`CASCADE4=1 dossier_quality_cascade.py adm1`, own run
  dir `runs/dossier-quality-cascade-adm1-cascade4-20261130/`,
  manifest `research/dossier-quality-manifest-adm1-cascade4.json`,
  fresh $10 cap not approached): attempted 29 — written 28, rejected
  0, gap_no_json 1 (Nuristan). Spend $0.0692. No leak-repair
  remediation needed.
- Leak preflight on the 28 written (rendered, chrome-stripped gate +
  assert_user_text_clean): 28/28 clean. No repair lane needed.
- Rerate (`RERATE4=1 dossier_quality_rerate.py adm1`, own run dir /
  aggregate `dossier_quality_rerate_adm1_cascade4.json`, frozen
  presync from live previous finals, fresh $10 cap): 168 calls —
  ok 151 / rejected 17 / transport_failure 0; spend $0.8166;
  stopped=None. 28/28 fully rerated.
- Sync: 28 finals to data/admin1.json (score = iterativeScore =
  rerate_final, bands re-derived, provenance recorded). Cumulative
  fully rerated ADM1: 2,515 + 28 = 2,543 of 3,241 (cascade lineage
  2,543 of 2,554 flagged).
- Build/tests: build_data OK (233 countries, 3241 admin1); standard
  suite 40 passed; test_harness.py 83 passed; test_cascade3_gate.py
  11 passed; new test_cascade4_gate.py 7 passed.
- Cache: v=20261130p → v=20261130q (js/app.js, index.html).

### Still uncovered by name — CASCADE-4 (11 ADM1)

Excluded by decision (never retried): Kirinyaga (KEN)
[32016919B58720683486854] blind_gate_repair_failed true leak;
Saint John Figtree (KNA) [52472329B19766585583682]
blind_gate_repair_failed true leak; Delta Amacuro (VEN)
[42786344B20573203446638] blind_gate_post_repair ('delta' token);
San Fernando (TTO) [22272344B37363472324960] VIS_ANON;
BEJA (PRT) [24955722B69535494870966] VIS_ANON;
Inhambane (MOZ) [27363107B61969177237563] NATIONAL_DISPLACED;
Eastern Highlands Province (PNG) [602756B92248307115505]
NATIONAL_DISPLACED; Missouri (USA) [66186276B13694661525286]
META_NARRATIVE; Solothurn (CHE) [70761945B36749553910786]
META_NARRATIVE; Sipaliwini (SUR) [93550828B83086528091097]
HISTORICAL_OVERREACH.
Retried in CASCADE-4 scope, still gap_no_json (1): Nuristan (AFG)
[12653393B50755551382850].

Commit: see git log (CASCADE-4 ADM1 data commit; this amendment is
committed with it — hash recorded in the follow-up Report line).

## CASCADE-5 amendment — ADM1 scope, final 11 residuals (2026-12-21, completed)

Runtime-derived scope was exactly the 11 latest-non-written ADM1 residuals;
no CASCADE-4 written or unrelated record was included. Together with the
country amendment in `all-countries-rerun-report.md`, this completes all 14
residuals authorized for CASCADE-5 through general fixes only.

- Generation (`CASCADE5=1 CASCADE5_MAX_USD=10 dossier_quality_cascade.py
  adm1`, own run dir `dossier-quality-cascade-adm1-cascade5-20261130` and
  manifest `research/dossier-quality-manifest-adm1-cascade5.json`):
  attempted 11 — written 11, rejected 0, gaps 0; exit 0;
  `cascade5_stopped=None`. Manifest spend **$0.0246872304**, reconciled
  exactly as 11 generation charges totaling $0.0236943504 plus four bounded
  Delta Amacuro blind-field leak-repair calls totaling $0.00099288. Every
  paid call is represented; there is no missing or double-counted spend.
- Frozen schedule/preflight: the actual RERATE5 construction was mirrored
  offline before spend. Eleven focals × (parent + two siblings) × two
  repeats = **66 calls / 44 unique dossiers**. All 44 rendered focal and
  partner dossiers passed the chrome-stripped identity-leak and
  user-text gates; all 11 focals passed visible/blind validators. The run
  copy of `frozen-presync.json` is byte-identical to the original pre-sync
  snapshot (SHA-256
  `c264ef481d6b23e877f58f4ecadae8843b9341fee07de0d26e862397b5e83278`);
  seeds, priority, parent anchors and sibling partners were frozen, not
  recomputed from synced live scores.
- Rerate (`RERATE5=1 dossier_quality_rerate.py adm1`, own aggregate
  `analysis/dossier_quality_rerate_adm1_cascade5.json`, fresh $10 session
  cap): 66 calls — ok 53 / rejected 13 / **transport_failure 0**; spend
  **$0.329683276**; `stopped=None`; `rerate_uncovered=[]`. All 11 fully
  rerated with 6 pairs completed each. Pair-history and the adopted
  aggregate agree; stale per-iteration files were not used for judgment.
- Sync: 11 finals to `data/admin1.json`; `score = iterativeScore =
  rerate_final` and Cascade-5 provenance recorded. No band changed.
  Missouri also lost `displaySummary` through the established cascade
  `apply_write` behavior (only the eight dossier fields are written).

| ADM1 record | Seed | Final | OK pairs | Band |
|---|---:|---:|---:|---|
| BEJA (`24955722B69535494870966`) | 0.774167 | 0.741640642560 | 5/6 | Reduced Risk (unchanged) |
| Delta Amacuro (`42786344B20573203446638`) | 0.385833 | 0.377765196800 | 4/6 | High Risk (unchanged) |
| Eastern Highlands Province (`602756B92248307115505`) | 0.265000 | 0.292320000000 | 4/6 | High Risk (unchanged) |
| Inhambane (`27363107B61969177237563`) | 0.666758 | 0.645424076800 | 4/6 | Reduced Risk (unchanged) |
| Kirinyaga (`32016919B58720683486854`) | 0.307757 | 0.307286571008 | 6/6 | High Risk (unchanged) |
| Missouri (`66186276B13694661525286`) | 0.366820 | 0.346810777600 | 5/6 | High Risk (unchanged) |
| Nuristan (`12653393B50755551382850`) | 0.062857 | 0.078616465408 | 6/6 | Severe Risk (unchanged) |
| Saint John Figtree (`52472329B19766585583682`) | 0.480000 | 0.518832640000 | 6/6 | Elevated Risk (unchanged) |
| San Fernando (`22272344B37363472324960`) | 0.470607 | 0.479539701760 | 5/6 | Elevated Risk (unchanged) |
| Sipaliwini (`93550828B83086528091097`) | 0.551158 | 0.589995453440 | 5/6 | Elevated Risk (unchanged) |
| Solothurn (`70761945B36749553910786`) | 0.764167 | 0.756213504000 | 3/6 | Reduced Risk (unchanged) |

- Cumulative fully-rerated ADM1: 2,543 + 11 = **2,554 of 3,241**; cascade
  lineage **2,554 of 2,554 flagged**. No ADM1 remainder from the original
  14 CASCADE-5 residuals remains.
- Combined ADM1 generation + rerate spend: **$0.3543705064**. Combined
  CASCADE-5 country + ADM1 generation + rerate spend: **$0.4745968182**.
- Final snapshot-to-live audit: no non-derived change outside the 14
  intended country/ADM1 records. Other differences are confined to
  build-derived ranks and parent `divisionSpread` (KEN/MOZ/SUR/TTO/USA);
  sources and blind source summaries are unchanged.
- Build/tests: `tools/build_data.py` OK (233 countries, 3241 admin1 units);
  standard suite 40 passed; cascade suites 43 passed (25 CASCADE-5 plus 18
  CASCADE-3/4); `test_harness.py` 83 passed.
- Cache: v=20261130q → **v=20261130r** (`js/app.js` ×2, `index.html`).

Commit: `4bf534f2` (pushed to `origin/main`; cache `v=20261130r`).

### Post-push review close-out (2026-12-21)

The detached final harness exited 0 with 83/83 tests passing (335.625s).
Independent read-only review found no deployment blockers and verified the
reported staged-set, score, cost, lineage, and cache claims against the
supplied bounded audit artifacts.

- **P2 follow-up — general evidence/chronology quality (non-blocking):** the
  regenerated Missouri summary says an injunction was denied on 29 August
  2023, “so” the law took effect on schedule, while giving 28 August 2023 as
  the effective date; its caveat also calls 29 August immediately before that
  effective date. The summary places counsel’s appeal announcement after the
  2026 supreme-court decision, whereas the retained source summary dates it
  to the 2024 trial ruling. These are unresolved source/chronology
  consistency issues, not a license for a unit-specific prose edit. Record
  them for a general generator/validator sweep of date ordering and
  source-attribution chronology across generated dossiers, with any affected
  records regenerated and rerated through the normal pipeline. No dossier
  prose was hand-edited and no identity-leak check was weakened. Per
  `README.md` ## Deployment, this flagged uncertainty is recorded here and
  does not block the authorized deployment.

### CI and published-artifact close-out (2026-12-21)

- The post-push validation runs for `4bf534f2` and `1d8a3735` (runs 645/646)
  failed before executing any job step because the pre-existing workflow used
  an invalid plain-scalar heredoc at `.github/workflows/validate.yml#L35`.
  A clean-checkout reproduction of every workflow step at `4bf534f2` passed,
  so this was a CI syntax defect, not a CASCADE-5 data regression.
- CI fix commit `f6efbe0c` converted the boundary check to a YAML block
  scalar, preserved its Python logic, and added regression assertions to the
  existing freeze/CI test (test count unchanged). PyYAML parsing and the
  extracted boundary step passed; the standard suite remained 40/40; focused
  independent review found no blockers. No score or dossier changed.
- GitHub validation run **647** for `f6efbe0c` completed **Success** in 53s;
  Pages build/deployment run **600** completed **Success** in 1m17s. The only
  annotations were upstream Node.js 20 deprecation warnings for Actions.
- Final published-artifact verification at `2026-12-21T03:59:07Z`: live
  `index.html` and `js/app.js` carry all three `v=20261130r` references; live
  `data/countries.json` (233 records) and `data/admin1.json` (3,241 records)
  are byte-identical to the local deployed files, and every one of the 14
  intended scores matches its adopted rerate aggregate. Live/local SHA-256:
  countries `2f6c5df970380c3df32ccfbf2a722b754bf0380b6e9396064e9e439e594c6087`;
  ADM1 `ee34ca1a78669ce4fbfec99afad8ceba95bfdfbafdcff7548ff9d7ebcc6a5bed`.
  The authorized CASCADE-5 data lane is therefore deployed and verified.

## CASCADE-6 close-out (2026-12-26) — adm1 lane

Scope/root cause and fixes: see the CASCADE-6 close-out in
`all-countries-rerun-report.md` (off-topic source pruning, per-link
review, 17-record intake, 40-dossier regeneration incl. 36 adm1,
check_blind routing/leak-repair hardening, harness external-denominator
guard; no upper clamp, no weakened identity-leak detection, no
hand-edited prose).

Rerate (adopted aggregate `dossier_quality_rerate_adm1_cascade6.json`, run
`dossier-quality-rerate-adm1-cascade6-20261226`, seed 20261127): 116/116
adm1 focals fully rerated (36 regenerated + 5 blind-only-own + 75
parent-framework-children incl. COD 26, MDV 19), 688 calls,
`transport_failure=0`, `rerate_uncovered=[]`, spend $2.9862255279. Country
lane: 5/5, $0.1495794469. Focal total 121; 15 adm1 band crossings.
Frozen-presync SHA256
`d2fa3674c2c193ea7d92bc49825c68877f14389347070d04352f146d50a175ae`.

Sync via the established CASCADE-5 mechanism + RERATE6 mode
(`adm1_sync_finals.py` 116, `sync_rerate_finals_broader.py` 5), then
`tools/build_data.py` (233 / 3241). Record-wise verification: only the
121 focals' score fields changed intentionally; all other changes
derived-only; no sources/prose/blind changes from sync. Cache
v=20261130s. Deploy commit/CI/live verification:
`/tmp/wcape-forensics/deploy-results.json`.

## CASCADE-7 close-out (2026-12-27, deployed) — adm1 lane

Scope (evidence-quality remediation): 53-URL re-review wave; 72
source-summary corrections on 70 records via full-text-verified
exact-match propagation (36 URLs); 1 restore (Central Luzon
`36201628B47630810559445` <- Philippines TIP); 74 dossiers regenerated
(25 country + 49 adm1), incl. 5 gate rejections repaired (IND, Andaman,
Gujarat, North Carolina, Nova Scotia); 392 units rerated (25 country +
367 adm1; adm1 lane 367 focals incl. 49 regenerated + parent-framework
children). Root-cause fixes: `review_link.py` HTML prompt cap
12000->120000 + PDF cap 30000->150000 + `text_truncated` flag +
truncated-negative -> unverifiable + wrapper/binary-no-text ->
unverifiable + Wayback raw-PDF fetch; `apply_link_review.py`
`_materially_differs` + `is_full_text_verified` + `--only-urls` +
`--restore-from-baseline` + `find_verdict_exact` (exact match for
propagation/restore, prefix match only for pruning);
`consolidate_record.py`: `_negation_governs` mid-paragraph fix +
`derive_blind_source_summaries` bounded count_mismatch retry; sync
RERATE7 mode + record-wise verification
(`adm1_sync_finals.py`). Spend: regen ~$0.2834 + rerate country
$0.6685538607 + adm1 $8.9400977791 = $9.6087, plus review waves
~$0.1527. Band crossings: 35 total (3 country; 32 adm1 — full list in
`/tmp/wcape-forensics/cascade7-sync-verify.json`). Postconditions:
both aggregates `transport_failure=0`, `rerate_uncovered=[]`;
sync unexpected=0, 0 sources/prose/blind mutations, 2628 non-focal
adm1 derived-only changes. Deploy verification: live sha256 countries
`92f8ec35f6a8a8bc9d90f67587670e43f2f63f9bff31df908dcdf7f91766091b`,
admin1 `c448e3d1c43fec83dc4f0741515ac049169dcb250f298b628ed28a3284d66595`
(byte-identical to local; 233 countries / 3241 ADM1; cache
v=20261130t); CI 9b5d4d0f validate+Pages success (Python-3.12 CI fix:
pip install pytest + `encoding=utf-8`; see
`/tmp/wcape-forensics/ci-fix-results.json`). Machine record:
`/tmp/wcape-forensics/cascade7-deploy-results.json`.

## CASCADE-8 close-out (2026-12-28) — adm1 lane

Scope/root cause: CASCADE-8 chronology grounding (P2 from CASCADE-5 review).
Visible prose carried unsupported full dates conflating source publication
(dateline) dates with event dates and unstated relative ordering. General
fix, no weakened gates, no hand-edited prose: `consolidate_record.py`
CHRONOLOGY GROUNDING prompt block + published-date source inventory +
deterministic `chronology_grounding_problems` gate (full day-month-year
dates only; years advisory; proper-noun statute years/decades exempt),
wired in `dossier_quality_cascade.pre_gate_problems`; bounded grounding
retry (max 2) + strict semantic audit on forced lanes. Deterministic
sweep flagged 15 dossiers; all 15 regenerated gate-clean (8 country +
7 adm1: 66186276B79689460185872 South Carolina, 64170238B96397749018979
Monaco, 31927357B79016588373767 Distrito Federal, 65028918B84835514626455
West Papua, 19338628B95725112529620 Provence-Alpes-Côte d'Azur,
28173009B21416061393121 Belgorod Oblast, 25984515B30494634933389 Sakarya);
regen spend $0.1241806468.

Rerate (adopted aggregate `dossier_quality_rerate_adm1_cascade8.json`, run
`dossier-quality-rerate-adm1-cascade8-20261228`, seed 20261127): 137/137
adm1 focals fully rerated (7 regenerated + 130 parent-framework children),
810 schedule calls, `transport_failure=0`, `rerate_uncovered=[]`, spend
$3.3216255306. Country lane: 8/8, $0.2061447321. Focal total 145. Band
crossings: 10 total, all adm1, 0 country (South Carolina High->Elevated;
Ituri/Maniema/South Kivu/Bouira/SYN-ESH Severe->High; Canton Remich/
Canton Esch-sur-Alzette/Canton Luxembourg/Canton Capellen Low->Reduced).
Frozen-presync SHA256 countries
`aa6d0857cfec751a85c5f7ee8282c63e54abb0404d5597275e2c522c40db6d15`,
admin1
`1ef562efdb2822d381905aa695b90cd5f7dd9f214d81d78aa298ff5a729b7b47`.

Sync via RERATE8 mode (`sync_rerate_finals_broader.py` 8 countries,
`adm1_sync_finals.py` 137 adm1) then `tools/build_data.py` (233 / 3241, 0
bad bands). Independent record-wise verification vs pre-sync copies:
unexpected=0, 0 sources/prose/blind/identity mutations, 137/137 adm1 +
8/8 country focals score-changed and matching aggregates, non-focals
derived-only (36 country / 2047 adm1). Machine record:
`/tmp/wcape-forensics/cascade8-sync-verify.json`. Cache
v=20261130t -> v=20261130u (js/app.js x2, index.html x1). Post-build
sha256: countries
`1814360871415831e88b87f8cb2af2a66640f035ba1aa49ca57cb431e895fe14`,
admin1
`e3e31b5d36ae3bb2c6cfa51c5c4377fd3a2547802c080421b519aab6e1153576`.
Spend total: regen $0.1241806468 + rerate country $0.2061447321 + adm1
$3.3216255306 = $3.6519509075. Deploy verification: verified 2026-12-28 (commit
90e5e5b8; live byte-identical, cache v=20261130u, 145/145 focals;
see `/tmp/wcape-forensics/cascade8-deploy-results.json`.
