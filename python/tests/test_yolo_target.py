import copy
import html
import json
from pathlib import Path
import tempfile
import unittest

from postfiat_rpc.yolo_target import registration, registration_id, decode_public_values, submit_operation, main, report_html

FIXTURE = Path(__file__).parents[2] / 'crates/execution/testdata/yolo-target-v1-synthetic-proof.json'


def inputs():
    fixture = json.loads(FIXTURE.read_text())
    public, proof = bytes.fromhex(fixture['publicValuesHex']), bytes.fromhex(fixture['proofCalldataHex'])
    values = decode_public_values(public)
    config = {key:values[key] for key in ('program_sha256','methodology_sha256','parameter_manifest_sha256',
        'collection_manifest_sha256','series_id_sha256','underlier_id_sha256','epoch_sha256','prior_state_sha256')}
    config.update(registrant='synthetic-registrant',submitter='synthetic-submitter',
        sp1_program_vkey=fixture['program']['programVkey'],replay_id_sha256='ab'*32,activation_height=12)
    return config, public, proof


class YoloTargetTest(unittest.TestCase):
    def test_real_public_proof_operation_preserves_all_bytes(self):
        config, public, proof = inputs()
        operation = submit_operation(config, public, proof)
        self.assertEqual(bytes(operation['sp1_proof_bytes']), proof)
        self.assertEqual(bytes(operation['sp1_public_values']), public)
        self.assertEqual(operation['values'], decode_public_values(public))
        self.assertEqual(registration_id(dict(reversed(list(config.items())))), registration_id(config))

    def test_each_required_registration_field_affects_identity(self):
        config, _, _ = inputs()
        for field in config:
            changed = copy.deepcopy(config)
            changed[field] = 13 if field == 'activation_height' else ('0x'+'ee'*32 if field == 'sp1_program_vkey' else 'ee'*32)
            self.assertNotEqual(registration_id(config), registration_id(changed), field)
            del changed[field]
            with self.assertRaises(ValueError): registration(changed)

    def test_prior_state_and_manifest_substitution_reject(self):
        config, public, proof = inputs()
        for field in ('prior_state_sha256','collection_manifest_sha256','program_sha256','parameter_manifest_sha256','epoch_sha256'):
            changed = {**config,field:'ee'*32}
            with self.assertRaises(ValueError): submit_operation(changed,public,proof)

    def test_unknown_versions_lengths_and_counts_reject(self):
        _, public, _ = inputs()
        for altered in (public[:-1],public+b'0',b'UNKNOWN!'+public[8:],public[:11]+b'\2'+public[12:], public[:400]+b'\0'*4+public[404:]):
            with self.assertRaises(ValueError): decode_public_values(altered)

    def test_cli_outputs_are_create_only_and_viewer_escapes_node_text(self):
        config, public, proof = inputs()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); (root/'config.json').write_text(json.dumps(config)); (root/'public.bin').write_bytes(public); (root/'proof.bin').write_bytes(proof)
            args=['prepare-submit','--config',str(root/'config.json'),'--public-values',str(root/'public.bin'),'--proof-calldata',str(root/'proof.bin'),'--output',str(root/'operation.json')]
            self.assertEqual(main(args),0)
            with self.assertRaises(FileExistsError): main(args)
            report={'schema':'postfiat.yolo.target_receipt_query.v1','chainId':'<script>alert(1)</script>','registrationId':registration_id(config),'finality':None}
            (root/'receipt.json').write_text(json.dumps(report))
            self.assertEqual(main(['html','--receipt',str(root/'receipt.json'),'--output',str(root/'receipt.html')]),0)
            page=(root/'receipt.html').read_text()
            self.assertNotIn('<script>',page);self.assertIn('&lt;script&gt;',page)

    def test_receipt_viewer_handles_optional_sections(self):
        schema = {'schema': 'postfiat.yolo.target_receipt_query.v1'}
        unsafe = '<script>alert("receipt")</script>&'
        finality = {'status': 'unfinalized', 'detail': unsafe}
        complete = {
            'chainId': unsafe, 'registrationId': 'example-registration',
            'receipt': {'inclusion_height': 0, 'transaction_hash': 'example-tx'},
            'registration': {'operation': {'program_sha256': unsafe, 'sp1_program_vkey': 'example-key'}},
            'finality': finality,
        }
        cases = [
            ('scalar', {'receipt': 1, 'registration': 'unknown'}, 'Malformed', 'Unavailable', 'Unavailable'),
            ('absent', {}, 'Absent', 'Unavailable', 'Unavailable'),
            ('null', {'receipt': None, 'registration': None}, 'Absent', 'Unavailable', 'Unavailable'),
            ('empty', {'receipt': {}, 'registration': {}}, 'Absent', 'Unavailable', 'Unavailable'),
            ('empty list', {'receipt': [], 'registration': []}, 'Malformed', 'Unavailable', 'Unavailable'),
            ('null operation', {'registration': {'operation': None}}, 'Absent', 'Unavailable', 'Unavailable'),
            ('scalar operation', {'registration': {'operation': 'unknown'}}, 'Absent', 'Unavailable', 'Unavailable'),
            ('list operation', {'registration': {'operation': [1]}}, 'Absent', 'Unavailable', 'Unavailable'),
            ('partial', {'receipt': {'inclusion_height': 0, 'transaction_hash': ''},
                         'registration': {'operation': {'program_sha256': unsafe}}},
             'Partial', '0', unsafe),
            ('invalid scalars', {'chainId': [], 'registrationId': {},
                                 'receipt': {'inclusion_height': False, 'transaction_hash': []},
                                 'registration': {'operation': {'program_sha256': 1}}},
             'Partial', 'Unavailable', 'Unavailable'),
            ('complete', complete, 'Present', '0', unsafe),
        ]
        for name, sections, status, height, program in cases:
            with self.subTest(name=name):
                value = {**schema, **sections}
                page = report_html(value)
                for label, item in {
                    'Receipt status': status, 'Inclusion height': height, 'Program': program,
                    'Chain': unsafe if name == 'complete' else 'Unavailable',
                    'Registration': 'example-registration' if name == 'complete' else 'Unavailable',
                    'Transaction': 'example-tx' if name == 'complete' else 'Unavailable',
                    'Verification key': 'example-key' if name == 'complete' else 'Unavailable',
                }.items():
                    self.assertIn(f'<th>{label}</th><td>{html.escape(item)}</td>', page)
                self.assertIn('<h2>Chain finality evidence</h2><pre>'
                              + html.escape(json.dumps(sections.get('finality'), indent=2)) + '</pre>', page)
                self.assertIn('<summary>Complete public response</summary><pre>'
                              + html.escape(json.dumps(value, indent=2)) + '</pre>', page)
                self.assertNotIn('<script>', page)

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'receipt.json'
            output = source.with_suffix('.html')
            args = ['html', '--receipt', str(source), '--output', str(output)]
            for invalid in (None, [], 'invalid', {'schema': 'unknown'}):
                with self.subTest(invalid=invalid):
                    source.write_text(json.dumps(invalid))
                    with self.assertRaisesRegex(ValueError, 'invalid receipt query schema'):
                        main(args)
                    self.assertFalse(output.exists())
            value = {**schema, 'receipt': [], 'registration': {'operation': None}}
            source.write_text(json.dumps(value))
            self.assertEqual(main(args), 0)
            self.assertEqual(output.read_text(), report_html(value))
            source.write_text(json.dumps({**schema, **complete}))
            with self.assertRaises(FileExistsError):
                main(args)
            self.assertEqual(output.read_text(), report_html(value))


if __name__ == '__main__': unittest.main()
