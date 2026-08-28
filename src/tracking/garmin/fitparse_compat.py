"""Kompatibilitaets-Patch fuer einen bekannten fitparse-Bug mit COROS-.FIT-Dateien.

COROS-Geraete (bestaetigt u.a. fuer COROS Pace 2) deklarieren manche uint32-Felder mit
Groesse 1 statt 4 Byte - ein Verstoss gegen die FIT-Spec. fitparse==1.2.0 (aktuell
installierte PyPI-Version) wirft dafuer eine harte FitParseError statt tolerant zu sein
(Live-Test: 379 von 559 gecachten COROS-.FIT-Dateien betroffen). Der fitparse-Maintainer
hat genau dieses Verhalten bereits als Bug akzeptiert und auf GitHub gefixt (PR #116,
gemerged 2020-12-16, "warn and fall back to byte encoding, rather than fail, in the case
of a mismatched field size") - der Fix ist nur noch in keinem PyPI-Release enthalten.

Dieses Modul kopiert FitFile._parse_definition_message() mit genau dieser einen Aenderung
(Fallback auf BASE_TYPE_BYTE statt raise) und ersetzt die Methode zur Importzeit. Sobald
eine neue fitparse-PyPI-Version den Fix enthaelt, kann dieses Modul entfernt und der Import
in fit_import.py geloescht werden (kurzer Test: bei den betroffenen Dateien aus
data/coros_backup/ sollte dann kein FitParseError mit "Invalid field size" mehr auftreten).
"""

import logging

from fitparse.base import (
    BASE_TYPE_BYTE,
    BASE_TYPES,
    MESSAGE_TYPES,
    DefinitionMessage,
    DevFieldDefinition,
    FieldDefinition,
    FitFile,
    get_dev_type,
)

logger = logging.getLogger(__name__)


def _parse_definition_message_tolerant(self, header):
    endian = '>' if self._read_struct('xB') else '<'
    global_mesg_num, num_fields = self._read_struct('HB', endian=endian)
    mesg_type = MESSAGE_TYPES.get(global_mesg_num)
    field_defs = []

    for n in range(num_fields):
        field_def_num, field_size, base_type_num = self._read_struct('3B', endian=endian)
        field = mesg_type.fields.get(field_def_num) if mesg_type else None
        base_type = BASE_TYPES.get(base_type_num, BASE_TYPE_BYTE)

        if (field_size % base_type.size) != 0:
            # Abweichend vom Original: statt FitParseError auf Byte-Encoding
            # zurueckfallen (siehe Modul-Docstring) statt die ganze Datei zu verwerfen.
            logger.warning(
                "Field size %d passt nicht zu Typ '%s' (erwartet Vielfaches von %d) - "
                "falle auf Byte-Encoding zurueck (bekannter COROS-FIT-Bug).",
                field_size, base_type.name, base_type.size,
            )
            base_type = BASE_TYPE_BYTE

        if field and field.components:
            for component in field.components:
                if component.accumulate:
                    accumulators = self._accumulators.setdefault(global_mesg_num, {})
                    accumulators[component.def_num] = 0

        field_defs.append(FieldDefinition(
            field=field,
            def_num=field_def_num,
            base_type=base_type,
            size=field_size,
        ))

    dev_field_defs = []
    if header.is_developer_data:
        num_dev_fields = self._read_struct('B', endian=endian)
        for n in range(num_dev_fields):
            field_def_num, field_size, dev_data_index = self._read_struct('3B', endian=endian)
            field = get_dev_type(dev_data_index, field_def_num)
            dev_field_defs.append(DevFieldDefinition(
                field=field,
                dev_data_index=dev_data_index,
                def_num=field_def_num,
                size=field_size,
            ))

    def_mesg = DefinitionMessage(
        header=header,
        endian=endian,
        mesg_type=mesg_type,
        mesg_num=global_mesg_num,
        field_defs=field_defs,
        dev_field_defs=dev_field_defs,
    )
    self._local_mesgs[header.local_mesg_num] = def_mesg
    return def_mesg


FitFile._parse_definition_message = _parse_definition_message_tolerant
