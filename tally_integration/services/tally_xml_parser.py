# -*- coding: utf-8 -*-
"""Parser service for Tally XML payloads and collections.

Parses exported Tally XML documents into clean Python dictionary structures for:
- All Master types (Groups, Ledgers, Units, Stock Groups, Stock Items, Cost Centres, Taxes, Godowns)
- All Voucher types (Sales, Purchase, Credit/Debit Notes, Receipts, Payments, Journals, Contras)
"""
import xml.etree.ElementTree as ET
from datetime import datetime
import re


def _clean_text(elem, tag_name, default=""):
    """Find text in child element safely."""
    if elem is None:
        return default
    child = elem.find(tag_name)
    if child is not None and child.text:
        return child.text.strip()
    return default


def _clean_float(elem, tag_name, default=0.0):
    """Find float in child element safely, stripping currency/UoM text."""
    val = _clean_text(elem, tag_name, "")
    if not val:
        return default
    # Extract leading float/negative number
    m = re.search(r"[-+]?\d*\.?\d+", val)
    if m:
        try:
            return float(m.group(0))
        except ValueError:
            return default
    return default


def _stock_quantity(item):
    """On-hand quantity of a <STOCKITEM>, or None when Tally did not report one.

    Tally exports a nil balance as an *empty* CLOSINGBALANCE tag, so an empty
    tag is a zero. A tag that is absent (partial export, older agent, custom
    TDL) says nothing about the stock and must never be read as zero.
    """
    closing = item.find("CLOSINGBALANCE")
    if closing is not None:
        text = "".join(closing.itertext()).strip()
        return _clean_float(item, "CLOSINGBALANCE", None) if text else 0.0
    return _clean_float(item, "OPENINGBALANCE", None)


def _parse_tally_date(date_str):
    """Parse Tally YYYYMMDD date string to YYYY-MM-DD."""
    if not date_str:
        return False
    clean = str(date_str).strip()
    if len(clean) == 8 and clean.isdigit():
        return f"{clean[:4]}-{clean[4:6]}-{clean[6:8]}"
    return clean


def parse_tally_xml_root(xml_content):
    """Parse raw XML string into an ElementTree root, sanitizing Tally control entities."""
    if not xml_content or not xml_content.strip():
        return None
    # Sanitize invalid XML control characters & numeric entity codes (e.g. &#4; used by Tally for system records)
    clean_xml = re.sub(r"&#0*([0-8]|1[1-2]|1[4-9]|2[0-9]|3[0-1]);", "", xml_content)
    clean_xml = re.sub(r"&#x0*([0-8BbCcEeFf]|1[0-9A-Fa-f]);", "", clean_xml)
    try:
        return ET.fromstring(clean_xml)
    except Exception:
        # Try stripping leading/trailing junk
        clean_xml = clean_xml.strip()
        idx = clean_xml.find("<ENVELOPE")
        if idx != -1:
            clean_xml = clean_xml[idx:]
        return ET.fromstring(clean_xml)


def parse_currencies_from_xml(root):
    """Parse all <CURRENCY> elements from XML."""
    currencies = []
    for c in root.iter("CURRENCY"):
        name = c.attrib.get("NAME") or _clean_text(c, "NAME")
        if not name:
            continue
        mailing_name = _clean_text(c, "MAILINGNAME") or _clean_text(c, "EXPANDEDSYMBOL") or ""
        orig_name = _clean_text(c, "ORIGINALNAME")

        # In Tally Prime, Indian Rupee symbol is stored as ASCII '?' in legacy codepages.
        if name == "?" or orig_name == "?" or mailing_name.upper() == "INR" or "rupee" in mailing_name.lower():
            symbol = "₹"
            mailing_name = "INR"
            name = "INR"
        else:
            symbol = orig_name or name
            if symbol == "?":
                symbol = mailing_name or name

        dec_symbol = _clean_text(c, "DECIMALSYMBOL", "paise")
        dec_places = int(_clean_float(c, "DECIMALPLACES", 2.0))
        guid = _clean_text(c, "GUID")
        alterid = _clean_text(c, "ALTERID")
        currencies.append({
            "name": name,
            "formal_name": mailing_name or ("INR" if symbol == "₹" else name),
            "symbol": symbol,
            "decimal_symbol": dec_symbol,
            "decimal_places": dec_places,
            "guid": guid,
            "alterid": alterid,
            "master_id": _clean_text(c, "MASTERID"),
            "remote_alt_guid": _clean_text(c, "REMOTEALTGUID"),
        })
    return currencies


def _identity(elem):
    """Tally identity fields common to every exported object."""
    return {
        "guid": _clean_text(elem, "GUID"),
        "alterid": _clean_text(elem, "ALTERID"),
        "master_id": _clean_text(elem, "MASTERID"),
        # Tally keeps the GUID supplied on import as REMOTEALTGUID. It is the
        # stable echo marker for records that Odoo created.
        "remote_alt_guid": _clean_text(elem, "REMOTEALTGUID"),
    }


def parse_groups_from_xml(root):
    """Parse all <GROUP> elements from XML."""
    groups = []
    for g in root.iter("GROUP"):
        name = g.attrib.get("NAME") or _clean_text(g, "NAME")
        if not name:
            continue
        groups.append(dict({
            "name": name,
            "parent": _clean_text(g, "PARENT", "Primary") or "Primary",
            "reserved_name": g.attrib.get("RESERVEDNAME") or _clean_text(g, "RESERVEDNAME"),
            "nature": _clean_text(g, "NATUREOFGROUP", ""),
        }, **_identity(g)))
    return groups


PARTY_ROOT_GROUPS = ("sundry debtors", "sundry creditors")
TAX_ROOT_GROUPS = ("duties & taxes",)


def build_group_tree(groups):
    """Map lower-case group name -> lower-case parent name."""
    return {(g.get("name") or "").lower(): (g.get("parent") or "Primary").lower() for g in groups or []}


def group_chain(parent, group_tree):
    """Return the group ancestry of a ledger, nearest first, e.g.
    ``["debtors - north", "sundry debtors"]``. Cycles are cut defensively."""
    chain = []
    node = (parent or "").strip().lower()
    while node and node != "primary" and node not in chain:
        chain.append(node)
        node = (group_tree or {}).get(node, "")
    return chain


def parse_ledgers_from_xml(root):
    """Parse all <LEDGER> elements from XML (both general accounts and parties)."""
    ledgers = []
    for l in root.iter("LEDGER"):
        name = l.attrib.get("NAME") or _clean_text(l, "NAME")
        if not name:
            continue

        parent = _clean_text(l, "PARENT", "")
        # Collect addresses
        addresses = []
        for addr in l.iter("ADDRESS"):
            if addr.text and addr.text.strip():
                addresses.append(addr.text.strip())

        # TallyPrime keeps GST/address data either on the ledger itself (older
        # releases) or in dated sub-lists (LEDGSTREGDETAILS / LEDMAILINGDETAILS).
        gst_reg = l.find(".//LEDGSTREGDETAILS.LIST")
        mailing = l.find(".//LEDMAILINGDETAILS.LIST")
        if not addresses and mailing is not None:
            addresses = [a.text.strip() for a in mailing.iter("ADDRESS") if a.text and a.text.strip()]
        gstin = (_clean_text(l, "PARTYGSTIN", "") or _clean_text(l, "GSTIN", "")
                 or _clean_text(gst_reg, "GSTIN", ""))
        pan = (_clean_text(l, "INCOMETAXNUMBER", "") or _clean_text(l, "PANNUMBER", "")
               or _clean_text(l, "PAN", ""))

        ledgers.append(dict({
            "name": name,
            "reserved_name": l.attrib.get("RESERVEDNAME") or "",
            "parent": parent,
            "opening_balance": _clean_float(l, "OPENINGBALANCE", 0.0),
            "gstin": gstin,
            "pan": pan,
            "state": (_clean_text(l, "LEDSTATENAME", "") or _clean_text(l, "STATENAME", "")
                      or _clean_text(l, "OLDLEDSTATENAME", "") or _clean_text(l, "STATE", "")
                      or _clean_text(mailing, "STATE", "") or _clean_text(gst_reg, "STATE", "")),
            "country": (_clean_text(l, "COUNTRYNAME", "") or _clean_text(l, "COUNTRYOFRESIDENCE", "")
                        or _clean_text(mailing, "COUNTRY", "") or "India"),
            "pincode": _clean_text(l, "PINCODE", "") or _clean_text(mailing, "PINCODE", ""),
            "email": _clean_text(l, "EMAIL", ""),
            "phone": _clean_text(l, "LEDGERPHONE", "") or _clean_text(l, "LEDGERMOBILE", ""),
            "credit_limit": _clean_float(l, "CREDITLIMIT", 0.0),
            "addresses": addresses,
            "gst_registration_type": (_clean_text(l, "GSTREGISTRATIONTYPE", "")
                                      or _clean_text(gst_reg, "GSTREGISTRATIONTYPE", "")),
            "tax_type": _clean_text(l, "TAXTYPE", ""),
            "gst_duty_head": _clean_text(l, "GSTDUTYHEAD", ""),
            "rate_of_tax": _clean_float(l, "RATEOFTAXCALCULATION", 0.0),
            "is_billwise": _clean_text(l, "ISBILLWISEON", "No").lower() in ("yes", "true", "1"),
            "is_tds_applicable": _clean_text(l, "ISTDSAPPLICABLE", "No").lower() in ("yes", "true", "1"),
            "is_tcs_applicable": _clean_text(l, "ISTCSAPPLICABLE", "No").lower() in ("yes", "true", "1"),
            "tds_section": _clean_text(l, "TDSSECTION", ""),
            "tcs_section": _clean_text(l, "TCSSECTION", ""),
        }, **_identity(l)))
    return ledgers


def parse_units_from_xml(root):
    """Parse all <UNIT> elements from XML."""
    units = []
    for u in root.iter("UNIT"):
        name = u.attrib.get("NAME") or _clean_text(u, "NAME")
        if not name:
            continue
        units.append({
            "name": name,
            "formal_name": _clean_text(u, "ORIGINALNAME", name),
            "decimal_places": int(_clean_float(u, "DECIMALPLACES", 0)),
            "uqc": _clean_text(u, "GSTREPUOM", ""),
            "guid": _clean_text(u, "GUID"),
            "alterid": _clean_text(u, "ALTERID"),
            "master_id": _clean_text(u, "MASTERID"),
            "remote_alt_guid": _clean_text(u, "REMOTEALTGUID"),
        })
    return units


def parse_stock_groups_from_xml(root):
    """Parse all <STOCKGROUP> elements from XML."""
    groups = []
    for group in root.iter("STOCKGROUP"):
        name = group.attrib.get("NAME") or _clean_text(group, "NAME")
        if name:
            groups.append({
                "name": name,
                "parent": _clean_text(group, "PARENT", "Primary"),
                "guid": _clean_text(group, "GUID"),
                "alterid": _clean_text(group, "ALTERID"),
                "master_id": _clean_text(group, "MASTERID"),
                "remote_alt_guid": _clean_text(group, "REMOTEALTGUID"),
            })
    return groups


def classify_ledger(record, group_tree=None):
    """Return ``(is_party, is_tax, chain)`` for a parsed ledger.

    With the company's group tree the ledger is classified by the reserved root
    group it rolls up to, so parties kept under custom sub-groups (for example
    "Debtors - North" under "Sundry Debtors") stay parties. Without a tree the
    immediate parent name is the only evidence available.
    """
    parent = (record.get("parent") or "").strip().lower()
    chain = group_chain(parent, group_tree) if group_tree else ([parent] if parent else [])
    tax_type = (record.get("tax_type") or "").strip().lower()
    is_tax = (any(g in TAX_ROOT_GROUPS for g in chain)
              or bool(record.get("gst_duty_head"))
              or tax_type in ("gst", "tds", "tcs", "vat", "cess", "excise", "service tax"))
    if group_tree:
        is_party = any(g in PARTY_ROOT_GROUPS for g in chain)
    else:
        is_party = any(k in parent for k in (
            "sundry debt", "sundry credit", "debtor", "creditor", "customer", "vendor", "supplier"))
        is_tax = is_tax or any(k in parent for k in ("duties", "taxes"))
    return is_party and not is_tax, is_tax, chain


def filter_ledgers_for_entity(records, entity, group_tree=None):
    """Split Tally's single Ledger collection into parties, taxes, and accounts."""
    result = []
    for record in records or []:
        party, taxish, chain = classify_ledger(record, group_tree)
        record["group_chain"] = chain
        if entity == "tax" and taxish:
            result.append(record)
        elif entity == "ledger" and party and not taxish:
            result.append(record)
        elif entity == "opening_balance" and not taxish:
            # Opening balances apply to both party and general ledgers.  The
            # ledger/account_ledger streams remain split to avoid creating
            # banks and income accounts as contacts.
            result.append(record)
        elif entity == "account_ledger" and not party and not taxish:
            result.append(record)
    return result


def parse_stock_items_from_xml(root):
    """Parse all <STOCKITEM> elements from XML with full inventory, rate, barcode, and batch/godown data."""
    items = []
    for s in root.iter("STOCKITEM"):
        name = s.attrib.get("NAME") or _clean_text(s, "NAME")
        if not name:
            continue

        op_qty = _clean_float(s, "OPENINGBALANCE", 0.0)
        cl_qty = _clean_float(s, "CLOSINGBALANCE", 0.0)
        op_rate = _clean_float(s, "OPENINGRATE", 0.0)
        cl_rate = _clean_float(s, "CLOSINGRATE", 0.0)
        standard_cost = _clean_float(s, "STANDARDCOST", 0.0)
        standard_price = _clean_float(s, "STANDARDPRICE", 0.0)
        op_val = abs(_clean_float(s, "OPENINGVALUE", 0.0))
        cl_val = abs(_clean_float(s, "CLOSINGVALUE", 0.0))

        rate = standard_cost or cl_rate or op_rate
        if not rate and op_qty and op_val:
            rate = op_val / op_qty
        elif not rate and cl_qty and cl_val:
            rate = cl_val / cl_qty

        # Zero is a valid closing balance; a missing one is unknown (None).
        on_hand_qty = _stock_quantity(s)

        mailing = s.find(".//MAILINGNAME")
        part_no = (_clean_text(s, "PARTNO") or
                   (mailing.text.strip() if mailing is not None and mailing.text else ""))
        barcode = _clean_text(s, "BARCODE")
        if barcode == name:
            barcode = ""

        batch_allocations = []
        for batch in s.iter("BATCHALLOCATIONS.LIST"):
            godown = _clean_text(batch, "GODOWNNAME", "")
            b_name = _clean_text(batch, "BATCHNAME", "")
            b_qty = _clean_float(batch, "CLOSINGBALANCE", 0.0) or _clean_float(batch, "OPENINGBALANCE", 0.0) or _clean_float(batch, "ACTUALQTY", 0.0)
            b_amt = abs(_clean_float(batch, "AMOUNT", 0.0))
            if godown or b_qty:
                batch_allocations.append({
                    "godown": godown or "Main Location",
                    "batch": b_name,
                    "qty": b_qty,
                    "amount": b_amt,
                })

        items.append({
            "name": name,
            "parent_group": _clean_text(s, "PARENT", "Primary"),
            "base_uom": _clean_text(s, "BASEUNITS", "Nos"),
            "hsn_code": _clean_text(s, "HSNCODE", "") or _clean_text(s, "HSNDESCRIPTION", ""),
            "barcode": barcode,
            "part_no": part_no,
            "description": _clean_text(s, "DESCRIPTION", ""),
            "opening_balance": op_qty,
            "closing_balance": cl_qty,
            "quantity": on_hand_qty,
            "rate": rate,
            "sale_price": standard_price,
            "opening_value": op_val,
            "closing_value": cl_val,
            "batch_allocations": batch_allocations,
            "guid": _clean_text(s, "GUID"),
            "alterid": _clean_text(s, "ALTERID"),
            "master_id": _clean_text(s, "MASTERID"),
            "remote_alt_guid": _clean_text(s, "REMOTEALTGUID"),
        })
    return items



def parse_cost_centres_from_xml(root):
    """Parse all <COSTCENTRE> elements from XML."""
    centres = []
    for c in root.iter("COSTCENTRE"):
        name = c.attrib.get("NAME") or _clean_text(c, "NAME")
        if not name:
            continue
        centres.append({
            "name": name,
            "parent": _clean_text(c, "PARENT", ""),
            "category": _clean_text(c, "CATEGORYNAME", "Primary Cost Category"),
            "guid": _clean_text(c, "GUID"),
            "alterid": _clean_text(c, "ALTERID"),
            "master_id": _clean_text(c, "MASTERID"),
            "remote_alt_guid": _clean_text(c, "REMOTEALTGUID"),
        })
    return centres


def parse_godowns_from_xml(root):
    """Parse all <GODOWN> elements from XML."""
    godowns = []
    for g in root.iter("GODOWN"):
        name = g.attrib.get("NAME") or _clean_text(g, "NAME")
        if not name:
            continue
        godowns.append({
            "name": name,
            "parent": _clean_text(g, "PARENT", "Primary"),
            "guid": _clean_text(g, "GUID"),
            "alterid": _clean_text(g, "ALTERID"),
            "master_id": _clean_text(g, "MASTERID"),
            "remote_alt_guid": _clean_text(g, "REMOTEALTGUID"),
        })
    return godowns


def _parse_single_voucher_element(v):
    """Parse a single <VOUCHER> ElementTree element into a dictionary."""
    vch_type = v.attrib.get("VCHTYPE") or _clean_text(v, "VOUCHERTYPENAME")
    vch_num = _clean_text(v, "VOUCHERNUMBER")
    date = _parse_tally_date(_clean_text(v, "DATE"))
    guid = _clean_text(v, "GUID")
    alterid = _clean_text(v, "ALTERID")
    party = _clean_text(v, "PARTYLEDGERNAME") or _clean_text(v, "PARTYNAME")
    narration = _clean_text(v, "NARRATION")
    reference = _clean_text(v, "REFERENCE")

    # Tally can return the same lines twice: ALLLEDGERENTRIES is the complete
    # accounting view, while LEDGERENTRIES (invoice view) repeats the party and
    # tax lines. Use exactly one list, preferring the complete one.
    ledger_nodes = (v.findall("ALLLEDGERENTRIES.LIST")
                    or v.findall("LEDGERENTRIES.LIST"))
    ledger_entries = []
    for le in ledger_nodes:
        led_name = _clean_text(le, "LEDGERNAME")
        if not led_name:
            continue
        amt = _clean_float(le, "AMOUNT", 0.0)

        # Bill Allocations
        bill_allocs = []
        for ba in le.findall(".//BILLALLOCATIONS.LIST"):
            bill_allocs.append({
                "name": _clean_text(ba, "NAME"),
                "type": _clean_text(ba, "BILLTYPE", "Agst Ref"),
                "amount": _clean_float(ba, "AMOUNT", 0.0),
            })

        # Cost Centre Allocations
        cc_allocs = []
        for ca in le.findall(".//COSTCENTREALLOCATIONS.LIST"):
            cc_allocs.append({
                "name": _clean_text(ca, "NAME"),
                "amount": _clean_float(ca, "AMOUNT", 0.0),
            })

        ledger_entries.append({
            "ledger": led_name,
            "amount": amt,
            "bill_allocations": bill_allocs,
            "cost_centres": cc_allocs,
        })

    # Parse Inventory Entries
    inventory_entries = []
    # A Stock Journal lists stock coming in (destination/production) under IN and
    # stock going out (source/consumption) under OUT, as verified on the closing
    # balances of a live TallyPrime. It may repeat the same lines in
    # ALLINVENTORYENTRIES. The IN/OUT lists carry the direction explicitly, so
    # prefer them and never combine both representations.
    inventory_nodes = ([(ie, -1) for ie in v.findall("INVENTORYENTRIESOUT.LIST")]
                       + [(ie, 1) for ie in v.findall("INVENTORYENTRIESIN.LIST")])
    if not inventory_nodes:
        inventory_nodes = [(ie, None) for ie in (v.findall("ALLINVENTORYENTRIES.LIST")
                                                 or v.findall("INVENTORYENTRIES.LIST"))]
    for ie, direction in inventory_nodes:
        item_name = _clean_text(ie, "STOCKITEMNAME")
        if not item_name:
            continue
        amt = _clean_float(ie, "AMOUNT", 0.0)
        qty = _clean_float(ie, "ACTUALQTY", 0.0) or _clean_float(ie, "BILLEDQTY", 0.0)
        if direction:
            qty = abs(qty) * direction
        rate = _clean_float(ie, "RATE", 0.0)
        disc = _clean_float(ie, "DISCOUNT", 0.0)
        gst_rate = (
            _clean_float(ie, "GSTRATE", 0.0)
            or _clean_float(ie, "GSTPERCENTAGE", 0.0)
            or _clean_float(ie, "BASICRATEOFINVOICETAX", 0.0)
        )
        if not gst_rate:
            # TallyPrime lists every duty head: CGST 9, SGST/UTGST 9, IGST 18.
            # The item's GST rate is their total, not the first head.
            heads = {}
            for rate_node in ie.findall(".//RATEDETAILS.LIST"):
                head = _clean_text(rate_node, "GSTRATEDUTYHEAD").upper()
                heads[head] = heads.get(head) or _clean_float(rate_node, "GSTRATE", 0.0)
            gst_rate = heads.get("IGST") or sum(
                v for k, v in heads.items() if k in ("CGST", "SGST", "UTGST", "SGST/UTGST"))
        if not gst_rate:
            for rate_node in ie.findall(".//RATEDETAILS.LIST") + ie.findall(".//GSTRATEDETAILS.LIST"):
                if _clean_text(rate_node, "GSTRATEDUTYHEAD").upper() in ("CESS", "STATE CESS"):
                    continue
                gst_rate = (_clean_float(rate_node, "GSTRATE", 0.0)
                            or _clean_float(rate_node, "GSTPERCENTAGE", 0.0)
                            or _clean_float(rate_node, "GSTRATEVALUATION", 0.0))
                if gst_rate:
                    break

        # Godown
        godown = _clean_text(ie.find(".//BATCHALLOCATIONS.LIST"), "GODOWNNAME", "Main Location") if ie.find(".//BATCHALLOCATIONS.LIST") is not None else "Main Location"

        allocations = []
        for batch in ie.findall("BATCHALLOCATIONS.LIST"):
            part = _clean_float(batch, "ACTUALQTY", 0.0) or _clean_float(batch, "BILLEDQTY", 0.0)
            if part:
                allocations.append({"godown": _clean_text(batch, "GODOWNNAME", "Main Location"),
                                    "qty": abs(part) * direction if direction else part})

        acc_alloc = ie.find("ACCOUNTINGALLOCATIONS.LIST")
        inventory_entries.append({
            "account_ledger": _clean_text(acc_alloc, "LEDGERNAME") if acc_alloc is not None else "",
            "item": item_name,
            "qty": qty,
            "rate": rate,
            "amount": amt,
            "discount": disc,
            "gst_rate": gst_rate,
            "godown": godown,
            "allocations": allocations,
        })

    # E-Way Bill details
    eway_elem = v.find(".//EWAYBILLDETAILS.LIST")
    if eway_elem is None:
        eway_elem = v.find(".//EWAYBILLDETAILS")
    eway_bill_no = _clean_text(eway_elem, "EWAYBILLNO") if eway_elem is not None else _clean_text(v, "EWAYBILLNO")
    eway_bill_date = _parse_tally_date(_clean_text(eway_elem, "EWAYBILLDATE") if eway_elem is not None else "")
    vehicle_no = _clean_text(eway_elem, "VEHICLENO") if eway_elem is not None else _clean_text(v, "VEHICLENO")
    distance = _clean_float(eway_elem, "TRANSPORTDISTANCE") if eway_elem is not None else _clean_float(v, "TRANSPORTDISTANCE")
    transporter_name = _clean_text(eway_elem, "TRANSPORTERNAME") if eway_elem is not None else _clean_text(v, "TRANSPORTERNAME")
    transporter_id = _clean_text(eway_elem, "TRANSPORTERID") if eway_elem is not None else _clean_text(v, "TRANSPORTERID")

    # E-Invoice / IRN details
    irn_elem = v.find(".//IRNDETAILS.LIST")
    if irn_elem is None:
        irn_elem = v.find(".//IRNDETAILS")
    irn = _clean_text(irn_elem, "IRN") if irn_elem is not None else _clean_text(v, "IRN")
    ack_no = _clean_text(irn_elem, "ACKNO") if irn_elem is not None else _clean_text(v, "ACKNO")
    ack_date = _clean_text(irn_elem, "ACKDATE") if irn_elem is not None else _clean_text(v, "ACKDATE")
    qrcode = _clean_text(irn_elem, "QRCODE") if irn_elem is not None else _clean_text(v, "SIGNEDQRCODE")

    # State flags
    is_cancelled = _clean_text(v, "ISCANCELLED").lower() in ("yes", "1", "true")
    is_deleted = _clean_text(v, "ISDELETED").lower() in ("yes", "1", "true")
    is_optional = _clean_text(v, "ISOPTIONAL").lower() in ("yes", "1", "true")

    # Bank instrument allocations (cheque / transaction ref)
    bank_elem = v.find(".//BANKALLOCATIONS.LIST")
    cheque_no = _clean_text(bank_elem, "INSTRUMENTNUMBER") if bank_elem is not None else ""
    cheque_date = _clean_text(bank_elem, "INSTRUMENTDATE") if bank_elem is not None else ""

    # Place of supply / State
    place_of_supply = _clean_text(v, "PLACEOFSUPPLY") or _clean_text(v, "STATENAME")

    return {
        "voucher_type": vch_type,
        "voucher_number": vch_num,
        "date": date,
        "guid": guid,
        "alterid": alterid,
        "master_id": _clean_text(v, "MASTERID"),
        "remote_alt_guid": _clean_text(v, "REMOTEALTGUID"),
        "is_invoice": _clean_text(v, "ISINVOICE").lower() in ("yes", "1", "true"),
        "party_ledger": party,
        "reference": reference,
        "narration": narration,
        "is_cancelled": is_cancelled,
        "is_deleted": is_deleted,
        "is_optional": is_optional,
        "cheque_no": cheque_no,
        "cheque_date": cheque_date,
        "ledger_entries": ledger_entries,
        "inventory_entries": inventory_entries,
        "eway_bill_no": eway_bill_no,
        "eway_bill_date": eway_bill_date,
        "vehicle_no": vehicle_no,
        "distance": distance,
        "transporter_name": transporter_name,
        "transporter_id": transporter_id,
        "irn": irn,
        "ack_no": ack_no,
        "ack_date": ack_date,
        "qrcode": qrcode,
        "place_of_supply": place_of_supply,
    }


def parse_vouchers_from_xml(root):
    """Parse all <VOUCHER> elements from XML root."""
    vouchers = []
    for v in root.iter("VOUCHER"):
        vch = _parse_single_voucher_element(v)
        if vch.get("voucher_type") or vch.get("voucher_number"):
            vouchers.append(vch)
    return vouchers


def iterparse_vouchers_from_xml(xml_stream_or_str):
    """Streaming iterator over <VOUCHER> elements to handle massive Day Book exports with minimal RAM."""
    import io
    if isinstance(xml_stream_or_str, str):
        # Sanitize control characters
        clean_xml = re.sub(r"&#0*([0-8]|1[1-2]|1[4-9]|2[0-9]|3[0-1]);", "", xml_stream_or_str)
        clean_xml = re.sub(r"&#x0*([0-8BbCcEeFf]|1[0-9A-Fa-f]);", "", clean_xml)
        source = io.StringIO(clean_xml)
    else:
        source = xml_stream_or_str

    context = ET.iterparse(source, events=("end",))
    for event, elem in context:
        if elem.tag == "VOUCHER":
            vch = _parse_single_voucher_element(elem)
            elem.clear()
            yield vch
