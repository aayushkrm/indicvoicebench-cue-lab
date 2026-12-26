"""One-command, offline verification of this exact Cue Lab release (POSIX)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

# Exact reviewed payload member bytes for this curated release. This lock
# guards the code we execute even if somebody regenerates a manifest.
# It does not authenticate this verifier or its own release manifest.
_PAYLOAD_LOCK = """60c9bdd905fcf45ac485c680d32e9773962cf061b6f041dcddd033911558a672  .gitignore
fe78768a5b13c2cf2f8b95e579b5b2894d321c8169aad12b502cc2ad17ea3b32  browser-qa.json
80f4a733d795a1753dda2d9522c20c32b60a95d7b44eb5e13207d7d6c27159b7  civil-date/MANIFEST.sha256
a0a34b8dd4abe05a74f91a46e377ed1746896f31b557cc8d566682c6a7f37dde  civil-date/POLICY.md
09f586ba96a8722d2ca8241e55b53ae4d34f4e6ffe46691d25d5edc7357ffefa  civil-date/QA.json
ab8c5d2293259a1e261c113586f5bc7533073bcdc3e043f471049aaa19d08dff  civil-date/README.md
27a8ba42eb58053b72b23d553f8bf9b6da72757d60a655a8ea4a24ea25a90336  civil-date/civil_date.py
242c359fa4fc900e55456b9e1262ed4251cc9f3ce564d54c9fe4100b90892e85  civil-date/development-controls.json
b5e6524f3e0c7ee54be748caea3bda5c257cec52a406ed2cc98bb37ea3824faa  civil-date/evaluate_controls.py
1086f56f00798e4432fc99979af5423764220416ce72f477df149f95d0d0b711  civil-date/reviewer-controls.json
44f50f2abaf09bedc522be964c35b51b280615bffe93b29f96b409be6058bbe1  civil-date/test_civil_date.py
24b04baf5e911791f8110b69e51d11c1529193783df43909249aac97facbfaae  currency-lab/MANIFEST.sha256
6884c1a0ebbd0e4ed9eb4b6b6123c2fee657d603853e19e5a115604ddfb97a4b  currency-lab/POLICY.md
5ab21f66814584fa6b27eafa26182f858c387fd954f44f0db942838357b13b84  currency-lab/QA.json
71b1e23254a543ab37502e1d9b3d40586d914a80c67390093c8ba27cb5e3bd3b  currency-lab/README.md
79a47471b4b7087c502cd6e466da32ec45daf13655116c3645ff64b911d47133  currency-lab/development-controls.json
f7b10d311f9f26e4f56e5d36ab6f99384d6b20abfa76b8f2f7c32bde83174926  currency-lab/evaluate_controls.py
270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733  currency-lab/inr_comparator.py
a9c59a7af5da294e111a51b7a97c20442df717bb9f559d859f3cf64caeb9e596  currency-lab/local_io.py
0f26179f7f8d6781ff073da525d45e8db047f6325e843de845eb069895da765a  currency-lab/reviewer-controls.json
ac13879cf9bc59796457eb3c7443f7b41b754734e68296ca49496cb89bb50929  currency-lab/reviewer-side-values.json
c2febb3ccd6958b1643c32e2df1f3aed6dc3278fdb89f864d6489d17c539a97a  currency-lab/test_inr_comparator.py
5b729a136e3515630b680abacad659e9f9a29260c7235bf0dfca38fe731df816  currency-lab/test_local_io.py
64c9557d1b3046a7ca43caccc01ee3f905bd09487e689c017488c0a167c0e4fd  currency-lab/test_reviewer_regression.py
0ee4b5c2baf3c88a50a48eec68b3873affeb9744935081da9a69c5c1de6c507d  currency-words/MANIFEST.sha256
908d02850248043772d8e2e3a011bcad9a439d49f940bdfc08997bf00553a9fc  currency-words/POLICY.md
39ef1fe451f503ae0dbd5a54237c6c170f0b7ab7e294d6361c6b3836a8e95734  currency-words/QA.json
970e49178751587bbcb3bb5f863c35bfab71852cf60b3f0a0db5fd422cbabc1c  currency-words/README.md
b9728699740a40df121c0b50b15e305ea5bd2c16c2c7a9323be3e93f110de629  currency-words/development-controls.json
6cfba7405fd7b28591ad92d89cef265e2af68a6f5f5fba5716cb4c5290f391b8  currency-words/evaluate_words.py
6466f7608b2d525183c965fbf6db21d764e09932a19919ceaa3a3dc49fceab5b  currency-words/inr_words.py
270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733  currency-words/reference/inr_comparator.py
d1bc9b89b417b81c0982de4058f9a5c985ffd9754e14cbee4060541f6ce16989  currency-words/reviewer-controls.json
45ba0a822a2aa2591ddfcbd2625eb7f1b41fa58f6d32e95023985acea4660daf  currency-words/test_words.py
03258460739c45763039a79f8a4af22259a16589aa35047f7be818d2d89714fe  data/examples.json
b2b34a7e2359561c77ee4f7aa8f964ad91ede5afe057f839f96abe384e946a8e  docs/ATOMIC-VARIANT-AUDIT.md
709637aa4a412080ab5f6f8f4489390d3b1fae9d44bda96ed5624a84206e1849  docs/CHANGE_REVIEW.md
117ad348416f674000e92b4e0c2d1632b48abdc896b6de16b8dc1018ecbd3cd3  docs/CHANGE_REVIEW_POLICY.md
675b1f85a035e4727d0fef8d417561d553270dfbb20e4ebcdd078af8c6519038  docs/EDIT-SIZE-AUDIT.md
e41869796597a68fdeadfe04b612e5b36f2ce35b3e8d9c19287efad00defd99c  docs/METHODOLOGY.md
71d6ee31e2c7c14dad86e82607150b00f1d0c86daa32b3a4c167b27dbbc3f910  docs/evidence-flow.svg
e5d01c86379e0d5c073bf18601221b694cdf475be18738d78deaba9139e1a536  document-source-review/MANIFEST.sha256
662a11b43c67bb2ba3a11e1a7b6a2304e9c84dad2e356f0754176018d6f3a932  document-source-review/README.md
7c8fdcca968304455a6c5a237652022d30ff814aa5275495b7efb7196c7fc4cf  document-source-review/fixture/constructed-mock-extract.json
b80f4f33e30438fdf3d6a922b48798222b41f71048e432c5c2c9661071b7bc0c  document-source-review/fixture/expected-regions.json
726196e6ad3ed72cc191131c39bea43dd62d030775e763b83ed1b1d45a84cfa5  document-source-review/fixture/schema.json
812cfeb0bd62cd09d6eb43a7a7b044353e2b21f7cb7625f629c6fba9924a59ea  document-source-review/fixture/synthetic-pickup-order.pdf
0ec409ee4226a4c663118ec9b362a3fc6dab9f7ab7aa794c2d8dbe0cfdc8260d  document-source-review/review_extract.py
33bb1dfcb2b8883a045693c71fd25db52d24b3f0abea3ecbf4ce8265acbf62cb  document-source-review/source-walkthrough-controls.json
7633330a2594d60ce6f36bafe37a51ed710d95f133b9770a21b4e13420bccd2d  document-source-review/source_walkthrough.py
f4a5e5e5388e932c6a1a037a26b901e860c67e1b377bf85b708aff58ba29c83c  document-source-review/test_review_extract.py
8469f94d9c68e1619dd1c45f92a7fc226c335e9f699952269b5b3d7f02ce057e  document-source-review/test_source_walkthrough.py
ca9e2614c9956b91f0923622e1f67eaea4b575c5b6443e63147c03031ed14a3f  field-batch/MANIFEST.sha256
376f0bcf9a5a8574c8f781776d2663c7eb7e699d38edf892f0c6a77453a17c68  field-batch/POLICY-BOUND-REVIEW.md
92fc1af775d4d44a94e92a291cf2e6c542b53f8ed2a1081cf0c8f34b2d8dbea9  field-batch/POLICY-GATE-STDIN.md
895c26d7eb3905b03682056e996a9cb9a55b694bbcaceb43323c285baed25110  field-batch/POLICY-GATE.md
187abb164dfd3a40083895c2fdbeec94664b65479ad391a2bb7abe67c192cdb0  field-batch/POLICY-V2.md
a9be88b1df9e434c0828694ad877df85a5dc569ff8ed8760addcf75ab17c7128  field-batch/POLICY.md
10f5fb691b2b5a1aadd074350510ff8de2ef41b2581f3b141f9240fc5de94e87  field-batch/README-BOUND-REVIEW.md
d4b1c005c8be8161c015d6188705cc37c0bb4b56e342c926d5655905cc2c8ceb  field-batch/README-GATE-STDIN.md
3de63401a6f6019d2bd0eac469de11cb6bdff953420f130114f8378f9541608c  field-batch/README-GATE.md
799ad6b1aef6ddad2ccfa3e327f307469795d805666664477b3dd10680a45d17  field-batch/README-LOCAL-HANDOFF.md
dbad0b80df62f7adee8906c93f770e60c9835254cdc966626178960681982660  field-batch/README-LOOPBACK-REVIEW.md
9d29c2402a727086f502b059a205e4f6ab2d7e75cf16e3e7f7cdeca4425ac47a  field-batch/README-REVIEWED-REMINDER.md
8264cfca318deca2d9cb9b28b220278f21fe4e33c07d23849a45eff5e1d1be0e  field-batch/README-V2.md
4a996f8f3ca1d7f6ccbcdbac039e055ee23b5d2a1023db5e438c0f820c74e0a3  field-batch/README-VOICE-PIPELINE.md
a0f03d767960d77d09047d59fc02548b6797fc2f8574fbce97b7df66aa3cede2  field-batch/README.md
6c7a0d9b52085069130d714705648554eec86739f037bde9a51dff00abd5eeb5  field-batch/bound-script-development.json
69f881bd20d563e7bd959c76d6dd3bc90fc2c17bb06348c5876d5f603c532cbd  field-batch/bound_script_review.py
ffda55543cafd937c5f05d925846d7ad83abc174dcb22ab1b2338bf045e8285a  field-batch/gate-stdin-controls.json
a4ae97786b53f5788b25049cbd397a08fa222c444a406232cdfb598c40e36cd8  field-batch/gate_stdin.py
8c716ddf2aedc4cebd9cc7a14f805d35471e3f811cd8630e11594597366a8385  field-batch/local-reminder-controls.json
4058644cb0825d2b31bac69ee515e520126ccbcafc612152776cc3f52862756b  field-batch/local_reminder_handoff.py
8e8367634303773dc3975a288e8e4a3aef4b222e11e9c86394c1260a4767a54a  field-batch/loopback_review_tool.py
29f285967c387c2ca85921fe5a1130130c4d1879aec7398d413324353ef41a87  field-batch/reusable-reminder-controls.json
c1623076142db779d00969033418ec345118b49895870dca4a687f009c28d44a  field-batch/reviewed_reminder_draft.py
da4a79e22f83d1502fbed843e576be0b0706d019b81c5402887fd1cbbbd1cae0  field-batch/script-change-boundaries.json
dcfd929a7d26b139b84b8d4da1ef5f9554f21e3ed1d2313858ed66cc0551e81f  field-batch/script-change-development.json
eca93033b64b994e5dbc13b270a30360e6e3e2bb55ed9bbed2f33f77dc15fe77  field-batch/script_change_gate.py
9a4f4f2692fc1c8ac994ecd4ddbfcf1dc5aa7cb0d8fc432d794370b10217655d  field-batch/test_bound_script_review.py
2fa889e4c21444383e4df9c9671813552be3fdbc5fc03a94a8215c751758dd5d  field-batch/test_gate_stdin.py
4fc0079ebfa46ea1385016e70c11e07042ac84c5288dc10bfa4dcf5cd6fc6316  field-batch/test_gate_stdin_recipe.py
888c50253d6c3f36b5a30133645b006f637d845d06163ac6c41226206309478b  field-batch/test_local_reminder_handoff.py
330a0031bea9c53610896c348320aa679d56427ded6a7515a9261bcdae64baa1  field-batch/test_loopback_review_tool.py
9682689f1edbc1490bca2f2565377ef9b1f5c762042fb7821abbd5d6b5962aa9  field-batch/test_reviewed_reminder_draft.py
1941ad297304853df4c13af50444b1485f837124b611cf266f9d7d579ca3513c  field-batch/test_script_change_gate.py
5585ad3c1e8ed40e16eac5056ae49e63059037cda48ce5a7396bd9c1817a1c2b  field-batch/test_typed_batch.py
41ee3c0349b0698bd8ce3dfb4b16e733b7062e0ac6e251a39480ee82a3c853bc  field-batch/test_typed_batch_v2.py
4ef9b882ee75055491ce966fcae9f6e79ceadaf40b87dcb930e6021fe339b168  field-batch/typed_batch.py
37567bffe241f3b9b1f1b89ec98d365f138a0e695e10c19129d87331288f1872  field-batch/typed_batch_v2.py
028d4cd2f08308c280f40b6408caa96f620aabc1362823cca26743075524f1c1  field-batch/voice-pipeline-examples.json
27bd68a035076568ebd60885780faee4f7f74520d98502d97f210ded461f64ce  field-batch/voice_pipeline_recipe.py
bd3db2aba54bf86d85f939dd79bebc29c85d93625c2b66233cd1360626d9fec5  hindi-clock/MANIFEST.sha256
e63ee229f6a7ddc7ee5d5fcb3432acac353e2cb0a28b1fb3eda32d407fcf2e3e  hindi-clock/POLICY.md
2e3b08978661983bf4d38903a23c87034ac1b8946b5fc7f5b8fdc1228269b594  hindi-clock/QA.json
d7a489677b1736758f895dfbfddeceb39282f3aa59704461083312d950dc4061  hindi-clock/README.md
b0147b956f191bb6d25bb7ca2d0b91b25c6838fb8e10a10a9aee2a6123152657  hindi-clock/development-controls.json
60513fffdbf09a6aa9380cc108eea21d91cc9d8efe1620688715625125cb4a44  hindi-clock/evaluate_clock.py
6a9929b113dd454665782cb62dcbf7a60e878f572aeec04c991c1752fbe2fd10  hindi-clock/hindi_clock.py
62cc4e42baeab444deb6bfb5c7a0b25c599641cdc675029d7cdd8b1a0ce0cb28  hindi-clock/reviewer-controls.json
a911b0451b48e1aea6103189551fdd9159c9bbb9c65f1dc818f7db478481b33a  hindi-clock/test_hindi_clock.py
651eeffecdf86e9e9bf363cd7961903941c6b5385e88faaadfb793b6491f899c  index.html
47813cd07f28dbb966b208f5513b67fd20afcac3fc90448945bced91a276ba49  listener-audit/CONCORDANCE.md
62d94b17188d217a4bf58872796ecd4074b2e8102eee16a47c493be7e39099ab  listener-audit/MANIFEST.sha256
9d858623019571a83cfb0c00780f51fa942097dc8b08996dfb268983c27c70d4  listener-audit/QA.json
c8138a799d125c41f15c08ddb8a376a10b3b439dbad0ebc98fbdcfa1251cd15e  listener-audit/README.md
fdc68a46c9d563899dea4d6780dbbde8280b8dee781dfd543f7ae495eea29dfc  listener-audit/concordance.py
a77975a070314d02b83d35c062c501b2fe7a56ab653064482487c2df87588dc6  listener-audit/concordance_tests/REFUSALS.json
1efafbf9eda040d953872a1575d022ac9de13cfd8f71c1d9098adaf3f888dd31  listener-audit/concordance_tests/fixtures/all-skipped/a.json
966db0a07d0b508803988295f6b7c42a74c4c5fd2be3352efeb7bf6533229108  listener-audit/concordance_tests/fixtures/all-skipped/b.json
2516d1c3df7901d8e2c256a26c5331d0de6fdf08670e134f4bf96e14b310da9c  listener-audit/concordance_tests/fixtures/all-skipped/expected-swapped.json
cac6f6a67ae7a2d350b4171a09c6e07f2dbb0895be5af7d3deb7d439f39f1dbe  listener-audit/concordance_tests/fixtures/all-skipped/expected.json
546f8c6312750ab958a4d2d1bd6dbea9f91864d1725feb7a0b4f23d8795bf0c4  listener-audit/concordance_tests/fixtures/all-skipped/manifest.json
c6cb9b071e6fd95a140dee7f2e17e870014b0bc304776210f3c9a39433a88f1d  listener-audit/concordance_tests/fixtures/incomplete/a.json
79e4cfc5724e53de7ba53f87e7ab30f26ca9c30261e999804319f8fe028e53fd  listener-audit/concordance_tests/fixtures/incomplete/b.json
096152da0080b346cee42e00e1004e3254e6922c360fbed8056ff26b84a2aef5  listener-audit/concordance_tests/fixtures/incomplete/expected-swapped.json
32dfbfde50d52baac939c064012b4f3f782dfd06a1f039fdba817f1221595491  listener-audit/concordance_tests/fixtures/incomplete/expected.json
f4a81a4424d9a1162d7621716c277da191aa0ac99935c74f4e71825dae8339fc  listener-audit/concordance_tests/fixtures/incomplete/manifest.json
8ba46657155307f63bac680245a5d23730cc2f9a1a6d9e76e041007777224f23  listener-audit/concordance_tests/fixtures/mixed/a-reformatted.json
b7f506f40baddecb0af14c6a903304ae278df7ee3c25c210bac8cffe5d635a76  listener-audit/concordance_tests/fixtures/mixed/a.json
3877e575a82addab071e831b1c69da279a86e5d48f8df71f2d82df922d2bbcb6  listener-audit/concordance_tests/fixtures/mixed/b.json
f02dca56e2ed65133ca6c132228ad4443068dcd9208a70a18f8b37dab838d30e  listener-audit/concordance_tests/fixtures/mixed/expected-reformatted.json
d4ea0429af6a1a5b91f338645a6a4e175570375e2b4087f8561f6ef245cb8ddf  listener-audit/concordance_tests/fixtures/mixed/expected-swapped.json
ebc1ffbdcc70f07a022565160ee3e7f75dd392d979d45ac92c20c875d8bbf94f  listener-audit/concordance_tests/fixtures/mixed/expected.json
c5afabb3b20357f2d64780d97174dfcb9a3e1edf2d2b7a95bfc774830bb1f344  listener-audit/concordance_tests/fixtures/mixed/manifest.json
6d675620d86c9c23cbdd78522674ab775cf121820c8421b60fca5d11f8a672d4  listener-audit/concordance_tests/test_concordance.py
6b860fbaa7680b304e042ad021bac8d5c1d42de9ef21d35fe1d448cff5836f26  listener-audit/examples/template-manifest.json
c49bc7395173af6abb779e7ba36f42cd51a348de23fa77701593bfc9a30f1fa0  listener-audit/examples/template-observations.json
b76c55afaa25b07393c1d22c09ecf5470b46e2c72b0f7e9323521a41d8baa89f  listener-audit/tests/test_validate.py
8619e72a69cda9eab08e9bb594ebfa1f6881921c125f5eddbb3d862f7a1897f4  listener-audit/validate.py
82d33b0c036403fdff0179d3698cfa2edc8393d22175c8f11f580c9097fca3c3  literal-digits/MANIFEST.sha256
46b74320978739eb5bab7c64e70bc9ffa39787d92384c1a6d0fd68f2b755e9a4  literal-digits/README-PROFILE-V2.md
2b7c289ccef6772f7e4f4ccc86a36838b58bac8c40dfec0c18ff10cac3069080  literal-digits/README-SOURCE-BOUND.md
30efad8e51592fa0e0759ae09e0adaf4ee63e6f3e67d2b852bd1027aa45209b5  literal-digits/README-SPAN.md
12dda1a798a242570c55b7aee68ecddee9879283e1a0a9d120d96cb6202c732b  literal-digits/README-WORD-READBACK.md
ad8ff9c44443eb2ee40fef88df5119da6b768743af551ac6f4dc043ecd79c4b5  literal-digits/README.md
3140e0948f144f10e669dc9c7324f3461a5e43c66b4cc5cc537f2b3899de5798  literal-digits/compare_tokens.py
378b1616a6894f92901d8c9afe1004ac8cc2b6b5a95cfd56393c046d2fe2c3d8  literal-digits/compare_word_readback.py
3449276b4a331fa1cf8d6b8e761752605fe56646cf7ded629e4179233a8959f9  literal-digits/select_span.py
7585818304d2bbc5477db5bec72e33f855b210b4dab359df45d8e24a38b2d79e  literal-digits/source-bound-literal-controls.json
8416403ed65eccdacc1475871ad2ab2e8ef6835ee169f024e3c7d1ad76fe6642  literal-digits/source_bound_literal.py
89a884b7045a8173433b0888f651017dfed50163ad425302d1b74bba7152df80  literal-digits/span-controls.json
3d2952461b206c6ec2329db97ef221bee717265fe15a44c5e29e22897c5059f6  literal-digits/test_compare_profiles.py
6793a6bc6bb2328ed4c971ce6928936c7487c1f8e06833db6745287be3be8db8  literal-digits/test_compare_tokens.py
4200f2a6966e8de23dedb06ff48e9f8f7ee3f2c7bba6f53091adbe120fe8da93  literal-digits/test_compare_word_readback.py
3d846f6be66559b8a5a0a634208c88aa0f893b22598a7ab6acd9b12557b92152  literal-digits/test_select_span.py
58c84a6a70f205608d60684a4bcb4e542018556d59cbca84ccfce6d14d60c631  literal-digits/test_source_bound_literal.py
f47b4d8ad2db4f739fda626ab1aad3149fa3518e5ac773eb705d3b25939e7d4f  literal-digits/word-readback-controls.json
5ebf7f93c56ac8bfa9d01c48238b40507a33ccfc8bef9298a466a50217527220  public-fixture-tools/DOCUMENT-EXTRACT.md
d5f099040bb1a3a03e4624572abd11951afc42a149102384cc3d85f5b8a495af  public-fixture-tools/MANIFEST.sha256
bbafd57cd747998bb0864a034b10d3848b5ae150b0489360f3562141eff6b08e  public-fixture-tools/QA.json
a0f33cdee7b938e307e389e62c82e2695a8d420ae041f9729e5762e0978073b4  public-fixture-tools/README.md
2b4d543201d6ec9db0e1e6518d4c776154be58eea969474f7473cf1ec4e72e43  public-fixture-tools/TRANSLATION.md
0a8c725a05dc66a94b57473198cf1edd22f75d97e7e398c2217026cf41eaafb1  public-fixture-tools/advisory.py
726196e6ad3ed72cc191131c39bea43dd62d030775e763b83ed1b1d45a84cfa5  public-fixture-tools/docai-fixture/schema.json
812cfeb0bd62cd09d6eb43a7a7b044353e2b21f7cb7625f629c6fba9924a59ea  public-fixture-tools/docai-fixture/synthetic-pickup-order.pdf
7a3d26a8e9b8458a3ba8331869e5be4d62ed89a0c8c18265e330e09fee07fbee  public-fixture-tools/docai_transport_tests/test_document_extract.py
0be2fa69656ec87ec7bdd1fec1b8b5f99289d21ff69e22a1f4adf0cdc72f0e22  public-fixture-tools/document_extract.py
c252eb5c4e651e4e0d63facb5420811414d5620663232383ee5e3cb1351dac10  public-fixture-tools/fixtures.py
eaaa44f192e93c4eb7db8ad7bfe755e3205eecf39ad6ae9e614ed4a3d9166b87  public-fixture-tools/http_body.py
daf6c60ef52dca5c20716f1683c090b244e0aaea9ab2bc5b2830376388b23d19  public-fixture-tools/synthesize.py
8e4ec7efcbceccc77f7f89970a2720d7e96bce8380942f533ea5a4ae7e3224b4  public-fixture-tools/tests/test_public_fixture_tools.py
ad9e62fca165227d2d02bebba19c4660d5c7b1def925a2c40cba7a3e3b8b0356  public-fixture-tools/translation_preview.py
04672947aed581bd9b538e98eadf711d7313a99d1f1931cd479af3a62356f20e  public-fixture-tools/translation_preview_tests/test_translation_preview.py
289cdeeb6496abd609d7805b94c3bae3e0a317ec801f50e9eefadde0d9521e05  public-fixture-tools/transport.py
3adf66b1c71b4f0423b7ab5e7a7187785c0d4a9ff48752e75f0ce6eb3253067e  public-transcription/BOUND-RECEIPT.md
63f541b8506bfd33bdcaedb38975350632ef5b8aaf3e3629e4a5d6fdab7b3ac2  public-transcription/DICTATE.md
58757039b71312f37d88b6990d0d7a4461a50618af6941d59bca5e57d8171686  public-transcription/MANIFEST.sha256
505c4d702552fe8ae856cb7ecc371632e9205de8b2d3855ef756a6ebd3f39b8d  public-transcription/QA.json
4fb11267dec1f8badaccee7247fc70f78769046964f7e993bff80ea279dc6143  public-transcription/README.md
be3408eb4da7637bf459220dc1849de8004630fcbe2ae2a3f38c801b49c57112  public-transcription/REVIEW-TRANSCRIPT.md
660e65002354f7bbb3685f4ad8de1f17bbdd99490bd3d7fad80fe3ac52309881  public-transcription/bound-receipt-controls.json
0c0be9a3bb03b6a9555b336841fbecc91b0d1f6a5589b5fbe889d37628354797  public-transcription/bound_receipt_tests/test_bound_receipt.py
a28c4cef84c6e59a4473e34fa650dcc9da55443d990d1daf13a09b841c8530c8  public-transcription/dictate_clip.py
d95a6518545c290ecfeedfc9a11a616ad1464e2e092b02f275198e0e1a3d1584  public-transcription/dictate_tests/test_dictate.py
eaaa44f192e93c4eb7db8ad7bfe755e3205eecf39ad6ae9e614ed4a3d9166b87  public-transcription/http_body.py
49520649c11b530c9f283f178a5453498d00da7befd86407b9727b5558fcd456  public-transcription/review-transcript-controls.json
f02874cb7b27e5ec46b47814cfa73d59db6bcdaeb71b870f39de48a7068dbd9b  public-transcription/review_dictate.py
8d46242ba8314afb20488fa1416747cf43c3b7c5dd76027d85aa4e7539bb75c5  public-transcription/review_transcript.py
55d376290bec66f305599871d16a07ccc3e9a108d96fb5b7be4aa2f8bc40985c  public-transcription/review_transcript_tests/test_review_transcript.py
0149c047b214ccef980600e2754f14086e4475dd529ff1e91e2972432d385e14  public-transcription/tests/expected-wav-sha-controls.json
1250d993074569eb66c8e1daee0783b993e95c65181ece8a9bb4c91fb0056431  public-transcription/tests/test_expected_wav_sha256.py
2bd4dcd53310a0935cbc8e59f2af617f1747d5c739afacc5cdabb226e03d6fb8  public-transcription/tests/test_transcribe.py
d9c751c8c316b6e3242a7a1d4eeb6d02e1f0fc33878735d0c4baadfc7a17900b  public-transcription/transcribe.py
e1071499d1acc6ba09a3ee2170982d14babf5f32ec7aa4fcb3453ccc8c4c1e09  src/cue-change-review.js
afc81bd4b3fcac4e9249b748c956b446eeea3877dba9349f7326300a87f82b3d  src/cue-check.js
b70a53a058fa3ea8a7dfac5a6c0acb2dc053d8973e947a89017ad3c45b4b39fc  src/index.template.html
655469cd736d3a863e916352080c482ade2b10f912590b8184cdee9aa99e3ac7  src/style.css
759b6d9296eec9871d0651770582a47c9e88dd784e1bca7e1f5dc6bc22fa85be  src/ui.js
d697351745463347ee7a3b1525f517c25170529461c6e3f0a0def24787899601  tests/change-review-controls.json
3949de9bbfd0a83aafe8f74c6953f53d8874e5167ed8999b5582e887278d6ddc  tests/property-qa.json
fa6df071b8ded35541b89f9bf4bdb48d2f9c1fb111deaf34ca98f48bdbba6953  tests/test_build.py
b377e25c437294e0337e6ddec79acd620b31df25b054d589c09db6974c00f1b6  tests/test_change_review.cjs
e1130022c2442ffa7f4fb91fe483c7d796fbad922b39f076d786fd498db94436  tests/test_demo.cjs
4399e8bb3369650e02264e984cbc2a5eb9252f5489a8c8cf9f4150e5f0842d2d  tests/test_properties.cjs
9726ca1b26bd424ac372917b3475dac8e9efc382827b89d95b0ca7231f8f6a25  tools/atomic_variant_audit.py
2329a28a88c3c6ca0d76d7a75ace941fb473479a0e000ea9ef9464e1170f8f68  tools/browser_qa.cjs
755dd0b7715c60464ddfe67135cd9b922b067d9228b8ff7e9ce33d09b2fb320a  tools/build.py
2442aed135eeb4305bd0bf769a52b5a445011214c46c829cf7aa764b27a875ce  tools/edit_size_audit.py"""
PINNED = dict((path, digest) for digest, path in (line.split('  ') for line in _PAYLOAD_LOCK.splitlines()))
PINNED['tests/test_verify_release.py'] = '87fe19e38ad799cf7660c2de3ceb3654e7c76ad04ecdea8bce675fb2a93da09d'
RELEASE_FILES = frozenset(PINNED) | frozenset({'MANIFEST.sha256', 'README.md', 'tools/verify_release.py', 'docs/RELEASE_VERIFICATION.md'})
NESTED = ('civil-date', 'currency-lab', 'currency-words', 'document-source-review', 'field-batch', 'hindi-clock', 'listener-audit', 'literal-digits', 'public-fixture-tools', 'public-transcription')
ROOT_MANIFEST = 'MANIFEST.sha256'
MANIFESTS = frozenset({ROOT_MANIFEST, *(p + '/' + ROOT_MANIFEST for p in NESTED)})
SHA_RE = re.compile(r'[0-9a-f]{64}', re.ASCII)
MANIFEST_LINE = re.compile(r'([0-9a-f]{64})  ([A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*)', re.ASCII)
MAX_FILE = 1024 * 1024
MAX_MANIFEST = 64 * 1024
MAX_TOTAL = 8 * 1024 * 1024
OUTPUT_LIMIT = 64 * 1024
TIMEOUT_SECONDS = 90
PROBE_TIMEOUT_SECONDS = 10
PROBE_OUTPUT_LIMIT = 1024

# No arguments, paths, executable names, model identifiers, or shell strings
# supplied by a caller are admitted into this fixed execution plan.
PY_FLAGS = ('-S', '-B', '-E', '-X', 'utf8')
# Fixed, bounded identity probes use the same resolved interpreters and private
# child environment as the checked suites. No caller code/flags or raw output.
PY_IDENTITY = ("import sys,unicodedata; v=sys.version_info; "
               "print(f'{v.major}.{v.minor}.{v.micro} {v.releaselevel} {v.serial} {unicodedata.unidata_version}')")
NODE_IDENTITY = "process.versions.node + ' ' + process.versions.unicode"
RUNTIME_PROBES = (
    ('python-identity', 'python', '.', ('-I', '-c', PY_IDENTITY)),
    ('node-identity', 'node', '.', ('-p', NODE_IDENTITY)),
)
PROBE_MAP = {row[0]: row for row in RUNTIME_PROBES}
# Strict stable dotted Node version; Python prerelease level/serial are
# separate fields. Accept numeric UCD versions only, no paths or free text.
_VERSION = rb'(?:0|[1-9][0-9]{0,2})'
_DOTTED3 = _VERSION + rb'\.' + _VERSION + rb'\.' + _VERSION
_PY_ID_RE = re.compile(rb'(' + _DOTTED3 + rb') (alpha|beta|candidate|final) (' + _VERSION + rb') (' + _DOTTED3 + rb')\n')
_NODE_ID_RE = re.compile(rb'(' + _DOTTED3 + rb') (' + _VERSION + rb'\.' + _VERSION + rb'(?:\.' + _VERSION + rb')?)\n')
SUITES = (
    ('standalone-build', 'python', '.', ('tools/build.py', '--check'), 'build', 1, 'deterministic HTML byte equality'),
    ('typed-field-controls', 'node', '.', ('tests/test_demo.cjs',), 'demo', 41, 'authored state and parser-boundary checks'),
    ('typed-field-properties', 'node', '.', ('tests/test_properties.cjs',), 'properties', 66920, 'generated time/code state cases'),
    ('time-code-change-review-tests', 'node', '.', ('tests/test_change_review.cjs',), 'change-review', 18, 'constructed paired Core traces and 18 descriptor/dependency/fault boundary recipes'),
    ('build-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_build.py', '-q'), 'unittest', 3, 'local build and CSP regression methods'),
    ('literal-digit-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_compare_tokens.py', '-q'), 'unittest', 6, 'constructed cross-script literal-sequence, actual CLI and local I/O methods'),
    ('indic-decimal-profile-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_compare_profiles.py', '-q'), 'unittest', 8, 'explicit ten-alphabet profile, exact legacy and actual CLI constructed boundaries'),
    ('literal-span-selector-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_select_span.py', '-q'), 'unittest', 7, 'constructed structural selection, original v2 token traces, fixed Unicode17 and actual CLI/source/I-O methods; review required'),
    ('source-bound-literal-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_source_bound_literal.py', '-q'), 'unittest', 17, 'constructed independently pinned written line/span, unchanged selector/v2 parity, hold/refusal and source/fault methods; review required'),
    ('singleton-word-readback-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_compare_word_readback.py', '-q'), 'unittest', 7, 'constructed mixed singleton written readbacks, frozen original v2 parity and actual CLI/source/I-O methods; review required'),
    ('inr-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'currency-lab', '-p', 'test_*.py', '-q'), 'unittest', 54, 'constructed INR policy and local-I/O methods'),
    ('inr-word-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'currency-words', '-p', 'test_*.py', '-q'), 'unittest', 12, 'constructed INR word grammar and visible regression methods'),
    ('hindi-clock-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'hindi-clock', '-p', 'test_*.py', '-q'), 'unittest', 12, 'constructed Hindi tagged clock grammar and visible regression methods'),
    ('civil-date-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'civil-date', '-p', 'test_*.py', '-q'), 'unittest', 17, 'constructed civil-date full trace, Gregorian arithmetic and fixed replay methods'),
    ('field-batch-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_typed_batch.py', '-q'), 'unittest', 15, 'explicit in-memory route, direct-trace and fixed-source boundary methods'),
    ('field-batch-v2-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_typed_batch_v2.py', '-q'), 'unittest', 16, 'explicit v2 route, v1 compatibility, direct-trace and fixed-source boundary methods'),
    ('script-change-gate-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_script_change_gate.py', '-q'), 'unittest', 14, 'constructed paired script-change transitions, exact v2 traces and boundary methods'),
    ('bound-script-review-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_bound_script_review.py', '-q'), 'unittest', 10, 'constructed exact bound snapshot/span, original gate report and capture/source/fault methods'),
    ('document-source-review-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'document-source-review', '-p', 'test_review_extract.py', '-q'), 'unittest', 10, 'fixed synthetic document metadata, original written traces and mandatory visible-only hold methods'),
    ('document-source-walkthrough-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'document-source-review', '-p', 'test_source_walkthrough.py', '-q'), 'unittest', 5, 'fixed invented document source-gate walkthrough and exact local failure controls'),
    ('gate-stdin-tests', 'python', 'field-batch', ('-m', 'unittest', 'test_gate_stdin', 'test_gate_stdin_recipe', '-q'), 'unittest', 22, 'constructed raw JSON/FD, exact gate report, fixed-source transport and fixed invented voice-workflow recipe methods'),
    ('local-reminder-handoff-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_local_reminder_handoff.py', '-q'), 'unittest', 7, 'fixed original bound reports and actual isolated SQLite consent, persistence, hold, replay, rollback and CLI methods'),
    ('reviewed-reminder-draft-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_reviewed_reminder_draft.py', '-q'), 'unittest', 17, 'constructed independent written intent/consent, real two-row SQLite persistence, replay/conflict and COMMIT busy/rollback methods'),
    ('loopback-review-tool-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_loopback_review_tool.py', '-q'), 'unittest', 11, 'actual loopback-only one-request HTTP, original gate parity, fixed-intent refusal and local source/I-O methods; no action'),
    ('transcription-tests', 'python', 'public-transcription', ('-m', 'unittest', 'discover', '-s', 'tests', '-q'), 'unittest', 38, 'mock transcription, local-input, optional captured-WAV digest and serialized-output methods'),
    ('dictate-review-tests', 'python', 'public-transcription', ('-m', 'unittest', 'discover', '-s', 'dictate_tests', '-q'), 'unittest', 22, 'invented raw/finished transitions, review-only provenance, degradation, one-shot mock transport and local receipt binding methods'),
    ('transcript-review-tests', 'python', 'public-transcription', ('-m', 'unittest', 'discover', '-s', 'review_transcript_tests', '-q'), 'unittest', 16, 'constructed declared intent and receipt Core traces, mock stdout handoff and bounded source, worker, FD and explicit paired-file capture methods'),
    ('bound-receipt-tests', 'python', 'public-transcription', ('-m', 'unittest', 'discover', '-s', 'bound_receipt_tests', '-q'), 'unittest', 8, 'constructed local captured-WAV receipt mock handoff, old parity, v2 Core and digest refusal methods'),
    ('fixture-tool-tests', 'python', 'public-fixture-tools', ('-m', 'unittest', 'discover', '-s', 'tests', '-q'), 'unittest', 49, 'mock fixture helpers and local-output methods'),
    ('document-extract-transport-tests', 'python', 'public-fixture-tools', ('-m', 'unittest', 'discover', '-s', 'docai_transport_tests', '-q'), 'unittest', 13, 'invented fixed PDF/schema dry CLI, one-shot mock transport, bounded gzip and private capture methods'),
    ('translation-fixture-tests', 'python', 'public-fixture-tools', ('-m', 'unittest', 'discover', '-s', 'translation_preview_tests', '-q'), 'unittest', 11, 'mock translation wire, actual local preview, fixed opt-in and separate literal-token methods'),
    ('listener-template-tests', 'python', 'listener-audit', ('-m', 'unittest', 'discover', '-s', 'tests', '-q'), 'unittest', 20, 'unfilled template and artificial structure methods'),
    ('listener-concordance-tests', 'python', 'listener-audit', ('-m', 'unittest', 'discover', '-s', 'concordance_tests', '-q'), 'unittest', 18, 'invented paired-report literal count, binding, refusal and CLI methods'),
    ('release-verifier-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_verify_release.py', '-q'), 'unittest', 42, 'local integrity, runtime identity and subprocess-boundary methods'),
)
SUITE_MAP = {row[0]:row for row in SUITES}


class Refusal(Exception):
    """An intentionally path-free, fixed error code."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_posix():
    # The exact guarantees rely on descriptor-relative POSIX operations.
    if (os.name != 'posix' or not all(hasattr(os, x) for x in ('O_NOFOLLOW', 'O_NONBLOCK', 'O_DIRECTORY', 'O_CLOEXEC', 'killpg'))
            or not {os.open, os.stat}.issubset(os.supports_dir_fd)
            or os.stat not in os.supports_follow_symlinks or os.scandir not in os.supports_fd):
        raise Refusal('unsupported-local-platform')


def _file_signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _dir_signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_mtime_ns, info.st_ctime_ns)


def _ignore(name, prefix):
    # Never stat, traverse, or copy these names into the executed snapshot.
    return (prefix == '' and name == '.git') or name in {'__pycache__', '.DS_Store'} or name.endswith('.pyc')


def _safe_path(path):
    return (isinstance(path, str) and bool(MANIFEST_LINE.fullmatch('0'*64 + '  ' + path))
            and not any(part in {'.', '..'} for part in path.split('/')))


def _read_file(fd, name, relative):
    cap = MAX_MANIFEST if relative in MANIFESTS else MAX_FILE
    before = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise Refusal('not-single-link-regular-file')
    if before.st_size < 0 or before.st_size > cap:
        raise Refusal('file-too-large')
    f = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
    try:
        opened = os.fstat(f)
        if not stat.S_ISREG(opened.st_mode) or _file_signature(before) != _file_signature(opened):
            raise Refusal('file-identity-changed')
        chunks = bytearray()
        while len(chunks) <= cap:
            block = os.read(f, min(64 * 1024, cap + 1 - len(chunks)))
            if not block:
                break
            chunks.extend(block)
            if len(chunks) > cap:
                raise Refusal('file-too-large')
        after = os.fstat(f)
        current = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if (_file_signature(before) != _file_signature(after) or _file_signature(before) != _file_signature(current)
                or len(chunks) != before.st_size):
            raise Refusal('file-identity-changed')
        return bytes(chunks)
    finally:
        os.close(f)


def _collect(root: Path) -> dict[str, bytes]:
    _require_posix()
    directories = {str(parent) for name in RELEASE_FILES for parent in PurePosixPath(name).parents if str(parent) != '.'}
    result = {}
    total = 0
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC

    def scan(fd, prefix, original):
        nonlocal total
        if not stat.S_ISDIR(original.st_mode):
            raise Refusal('not-release-directory')
        # First inventory only one directory level. Refuse unlisted names
        # before opening any file in that directory. No unlisted path is stat'ed.
        seen = set()
        found = []
        with os.scandir(fd) as entries:
            for entry in entries:
                name = entry.name
                if _ignore(name, prefix):
                    continue
                rel = prefix + name
                if rel in seen or (rel not in directories and rel not in RELEASE_FILES):
                    raise Refusal('unlisted-release-member')
                seen.add(rel)
                found.append((rel, name))
        for rel, name in sorted(found):
            if rel in directories:
                before = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if not stat.S_ISDIR(before.st_mode):
                    raise Refusal('not-release-directory')
                child = os.open(name, dir_flags, dir_fd=fd)
                try:
                    opened = os.fstat(child)
                    if _dir_signature(opened) != _dir_signature(before):
                        raise Refusal('directory-identity-changed')
                    scan(child, rel + '/', opened)
                    if _dir_signature(os.stat(name, dir_fd=fd, follow_symlinks=False)) != _dir_signature(before):
                        raise Refusal('directory-identity-changed')
                finally:
                    os.close(child)
            else:
                value = _read_file(fd, name, rel)
                total += len(value)
                if total > MAX_TOTAL:
                    raise Refusal('release-too-large')
                result[rel] = value
        if _dir_signature(os.fstat(fd)) != _dir_signature(original):
            raise Refusal('directory-identity-changed')

    try:
        before = os.lstat(root)
        if not stat.S_ISDIR(before.st_mode):
            raise Refusal('not-release-directory')
        fd = os.open(root, dir_flags)
        try:
            opened = os.fstat(fd)
            if _dir_signature(before) != _dir_signature(opened):
                raise Refusal('directory-identity-changed')
            scan(fd, '', opened)
            if _dir_signature(os.lstat(root)) != _dir_signature(before):
                raise Refusal('directory-identity-changed')
        finally:
            os.close(fd)
    except OSError:
        raise Refusal('release-read-refused') from None
    if set(result) != RELEASE_FILES:
        raise Refusal('missing-release-member')
    return result


def parse_manifest(data: bytes, expected: frozenset[str]) -> dict[str, str]:
    if len(data) > MAX_MANIFEST or not data.endswith(b'\n'):
        raise Refusal('malformed-manifest')
    try:
        lines = data.decode('ascii').split('\n')[:-1]
    except UnicodeDecodeError:
        raise Refusal('malformed-manifest') from None
    parsed = {}
    for line in lines:
        m = MANIFEST_LINE.fullmatch(line)
        if not m or not _safe_path(m[2]):
            raise Refusal('malformed-manifest')
        if m[2] in parsed:
            raise Refusal('duplicate-manifest-member')
        if m[2] not in expected:
            raise Refusal('unlisted-manifest-member')
        parsed[m[2]] = m[1]
    if set(parsed) != expected:
        raise Refusal('missing-manifest-member')
    return parsed


def verify_tree(root: Path, expected_manifest: str | None = None) -> tuple[dict[str, bytes], str]:
    if expected_manifest is not None and not SHA_RE.fullmatch(expected_manifest):
        raise Refusal('invalid-manifest-digest')
    files = _collect(root)
    root_hash = digest(files[ROOT_MANIFEST])
    if expected_manifest is not None and expected_manifest != root_hash:
        raise Refusal('manifest-digest-mismatch')
    actual = {k:digest(v) for k,v in files.items()}
    main = parse_manifest(files[ROOT_MANIFEST], RELEASE_FILES - {ROOT_MANIFEST})
    if any(actual[k] != v for k,v in main.items()):
        raise Refusal('root-checksum-mismatch')
    for prefix in NESTED:
        start = prefix + '/'
        manifest = start + ROOT_MANIFEST
        names = frozenset(k[len(start):] for k in RELEASE_FILES if k.startswith(start) and k != manifest)
        nested = parse_manifest(files[manifest], names)
        if any(actual[start + k] != v for k,v in nested.items()):
            raise Refusal('nested-checksum-mismatch')
    if any(actual[k] != v for k,v in PINNED.items()):
        raise Refusal('reviewed-payload-mismatch')
    return files, root_hash


def _make_snapshot(target: Path, files: dict[str, bytes]):
    if set(files) != RELEASE_FILES:
        raise Refusal('snapshot-member-mismatch')
    target.mkdir(mode=0o700)
    for name in sorted(files):
        dest = target.joinpath(*PurePosixPath(name).parts)
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(files[name])


def _runtime_paths() -> dict[str, str]:
    # Trust the caller's installed interpreters, not arbitrary command flags.
    # Only absolute PATH directories participate; no current-directory lookup.
    path = os.environ.get('PATH', os.defpath)
    absolute_dirs = [p for p in path.split(os.pathsep) if os.path.isabs(p)]
    node = shutil.which('node', path=os.pathsep.join(absolute_dirs)) if absolute_dirs else None
    try:
        if not node or not sys.executable or not os.path.isabs(sys.executable):
            raise Refusal('required-runtime-not-found')
        runtimes = {'python':str(Path(sys.executable).resolve(strict=True)), 'node':str(Path(node).resolve(strict=True))}
        for executable in runtimes.values():
            if (not os.path.isabs(executable) or os.pathsep in executable or not stat.S_ISREG(os.stat(executable).st_mode)
                    or not os.access(executable, os.X_OK)):
                raise Refusal('required-runtime-not-found')
        return runtimes
    except OSError:
        raise Refusal('required-runtime-not-found') from None


def _temporary_parent(root: Path) -> Path:
    # Avoid tempfile's implicit fallback to cwd (and its write probes).
    # A user-selected standard TMPDIR must already exist outside the release.
    selected = os.environ.get('TMPDIR', '/tmp')
    if not os.path.isabs(selected):
        raise Refusal('temporary-parent-refused')
    try:
        parent = Path(selected).resolve(strict=True)
        source = root.resolve(strict=True)
        if (parent == source or source in parent.parents or not stat.S_ISDIR(os.stat(parent).st_mode)
                or not os.access(parent, os.W_OK | os.X_OK)):
            raise Refusal('temporary-parent-refused')
        return parent
    except OSError:
        raise Refusal('temporary-parent-refused') from None


def _child_env(work: Path, runtimes: dict[str, str]) -> dict[str, str]:
    # Construct rather than filter os.environ; do not copy keys, proxies,
    # Python/Node loading options, config tokens or the caller's home.
    home = work / 'home'; temp = work / 'tmp'; cache = work / 'cache'
    for directory in (home, temp, cache):
        directory.mkdir(mode=0o700)
    return {'PATH':os.pathsep.join(dict.fromkeys(str(Path(p).parent) for p in runtimes.values())),
            'HOME':str(home), 'TMPDIR':str(temp), 'TMP':str(temp), 'TEMP':str(temp), 'XDG_CACHE_HOME':str(cache),
            'LANG':'C', 'LC_ALL':'C', 'PYTHONUTF8':'1', 'PYTHONNOUSERSITE':'1', 'PYTHONDONTWRITEBYTECODE':'1'}


def _kill_group(proc):
    # A reaped leader must not be used as a fresh PID/group target.
    if proc.returncode is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        raise Refusal('process-cleanup-failed') from None


def _fixed_command(suite_id: str, snapshot: Path, runtimes: dict[str, str]):
    if suite_id in PROBE_MAP:
        _, runtime, cwd, args = PROBE_MAP[suite_id]
    elif suite_id in SUITE_MAP:
        _, runtime, cwd, args, _, _, _ = SUITE_MAP[suite_id]
    else:
        raise Refusal('unapproved-suite')
    command = [runtimes[runtime], *(PY_FLAGS if runtime=='python' else ()), *args]
    return command, snapshot / cwd


def _capture(suite_id: str, snapshot: Path, runtimes: dict[str, str], env: dict[str, str]) -> bytes:
    command, cwd = _fixed_command(suite_id, snapshot, runtimes)
    try:
        proc = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                start_new_session=True, close_fds=True, shell=False)
    except OSError:
        raise Refusal('process-launch-failed') from None
    probe = suite_id in PROBE_MAP
    deadline = time.monotonic() + (PROBE_TIMEOUT_SECONDS if probe else TIMEOUT_SECONDS)
    output_limit = PROBE_OUTPUT_LIMIT if probe else OUTPUT_LIMIT
    output = bytearray()
    try:
        if proc.stdout is None:
            raise Refusal('process-capture-failed')
        fd = proc.stdout.fileno()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Refusal('process-timeout')
            readable, _, _ = select.select([fd], [], [], remaining)
            if not readable:
                raise Refusal('process-timeout')
            block = os.read(fd, min(8192, output_limit + 1 - len(output)))
            if not block:
                break
            output.extend(block)
            if len(output) > output_limit:
                raise Refusal('process-output-limit')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Refusal('process-timeout')
        try:
            code = proc.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            raise Refusal('process-timeout') from None
        if code:
            raise Refusal('process-exit-nonzero')
        return bytes(output)
    except (OSError, ValueError):
        _kill_group(proc)
        raise Refusal('process-capture-failed') from None
    except BaseException:
        _kill_group(proc)
        raise
    finally:
        if proc.stdout is not None:
            proc.stdout.close()


def _interpret_identity(probe_id: str, raw: bytes) -> dict:
    # Do not emit child stdout, paths, arbitrary fields or untrusted strings.
    # A report is runtime-reported identity, not executable authentication.
    if probe_id not in PROBE_MAP:
        raise Refusal('unapproved-suite')
    if type(raw) is not bytes or len(raw) > PROBE_OUTPUT_LIMIT:
        raise Refusal('unexpected-runtime-identity')
    if probe_id == 'python-identity':
        match = _PY_ID_RE.fullmatch(raw)
        if match:
            version, level, serial, ucd = (x.decode('ascii') for x in match.groups())
            if level == 'final' and serial != '0':
                raise Refusal('unexpected-runtime-identity')
            return {'version':version, 'releaselevel':level, 'serial':int(serial), 'unicode':ucd}
    elif probe_id == 'node-identity':
        match = _NODE_ID_RE.fullmatch(raw)
        if match:
            version, ucd = (x.decode('ascii') for x in match.groups())
            return {'version':version, 'unicode':ucd}
    raise Refusal('unexpected-runtime-identity')


def _interpret(suite_id: str, raw: bytes) -> dict:
    if suite_id not in SUITE_MAP:
        raise Refusal('unapproved-suite')
    _, _, _, _, kind, count, scope = SUITE_MAP[suite_id]
    try:
        out = raw.decode('utf-8', errors='strict').strip()
    except UnicodeDecodeError:
        raise Refusal('unexpected-suite-summary') from None
    if kind == 'build':
        valid = out == 'Standalone build verified.'
    elif kind == 'demo':
        valid = out.splitlines() == ['18 constructed illustration labels verified; 11 separate parser guard controls.', '12 additional input-boundary regressions verified.']
    elif kind == 'change-review':
        valid = out.splitlines() == ['78 complete constructed pairs and 61 malformed inputs verified in each of CommonJS and isolated VM.', '18 separate dependency, descriptor and fault boundary recipes verified.']
    elif kind == 'properties':
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError('duplicate output key')
                result[key] = value
            return result
        def nonfinite(_):
            raise ValueError('nonfinite output')
        try:
            value=json.loads(out, object_pairs_hook=unique, parse_constant=nonfinite)
        except (ValueError, RecursionError):
            raise Refusal('unexpected-suite-summary') from None
        expected = {'status':'PASS','scope':'synthetic parser arithmetic and format closure only, not measured speech or model quality',
                    'counts':{'clock':{'accept':8460,'reject':14400,'abstain':3060},'identifier':{'accept':10000,'reject':21000,'abstain':10000}},'total':66920}
        valid = json.dumps(value,sort_keys=True,separators=(',',':')) == json.dumps(expected,sort_keys=True,separators=(',',':'))
    elif kind == 'unittest':
        matches = re.findall(r'(?m)^Ran ([0-9]+) tests? in [0-9]+(?:\.[0-9]+)?s$', out)
        valid = matches == [str(count)] and out.splitlines()[-1:] == ['OK']
    else:
        valid = False
    if not valid:
        raise Refusal('unexpected-suite-summary')
    return {'suite':suite_id,'status':'PASS','count':count,'scope':scope}


def verify_release(root: Path, expected_manifest: str | None = None) -> dict:
    stage = 'source-integrity'
    checks = []
    report = {'schema':'cue-lab-offline-release-check/2','status':'FAIL','source_members':None,'manifests':None,
              'manifest_sha256':None,'external_manifest_digest_checked':False,
              'runtime_identity':{'python':None, 'node':None},'checks':checks,
              'browser_runtime':'NOT_TESTED','live_api':'NOT_TESTED','human_observations':'NOT_TESTED',
              'scope':'offline source consistency and separate constructed checks; no publisher authentication, model/speech quality, security certification or disclosure approval'}
    try:
        files, root_hash = verify_tree(root, expected_manifest)
        report.update(source_members=len(files),manifests=len(MANIFESTS),manifest_sha256=root_hash,
                      external_manifest_digest_checked=expected_manifest is not None)
        stage = 'runtime-selection'
        runtimes = _runtime_paths()
        stage = 'private-temporary-snapshot'
        with tempfile.TemporaryDirectory(prefix='cue-lab-verify-', dir=_temporary_parent(root)) as tmp:
            work = Path(tmp)
            info = os.lstat(work)
            if not stat.S_ISDIR(info.st_mode) or (info.st_mode & 0o077) or info.st_uid != os.getuid():
                raise Refusal('temporary-directory-not-private')
            snapshot = work / 'source'
            _make_snapshot(snapshot, files)
            copied, _ = verify_tree(snapshot, root_hash)
            if copied != files:
                raise Refusal('snapshot-byte-mismatch')
            env = _child_env(work, runtimes)
            for probe_id, runtime, _, _ in RUNTIME_PROBES:
                stage = probe_id
                report['runtime_identity'][runtime] = _interpret_identity(
                    probe_id, _capture(probe_id, snapshot, runtimes, env))
            for suite in SUITES:
                stage = suite[0]
                checks.append(_interpret(stage, _capture(stage, snapshot, runtimes, env)))
            stage = 'snapshot-recheck'
            after, _ = verify_tree(snapshot, root_hash)
            if after != files:
                raise Refusal('snapshot-byte-mismatch')
            stage = 'original-recheck'
            current, _ = verify_tree(root, root_hash)
            if current != files:
                raise Refusal('release-changed-during-check')
        report['status']='PASS'
    except Refusal as err:
        report.update(failed_stage=stage,reason=str(err))
    except Exception:
        report.update(failed_stage=stage,reason='local-verification-failed')
    return report


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    expected = None
    if args == ['--help']:
        print('Usage: python -I -S -B tools/verify_release.py [--expected-manifest-sha256 DIGEST]')
        return 0
    if args:
        if len(args)!=2 or args[0]!='--expected-manifest-sha256' or not SHA_RE.fullmatch(args[1]):
            print(json.dumps({'status':'FAIL','failed_stage':'arguments','reason':'invalid-arguments'}))
            return 2
        expected=args[1]
    # Do not accept caller-selected source paths or discover parent projects.
    root = Path(__file__).absolute().parent.parent
    try:
        report = verify_release(root, expected)
    except KeyboardInterrupt:
        print(json.dumps({'status':'FAIL','failed_stage':'interrupted','reason':'cancelled'}))
        return 2
    print(json.dumps(report,indent=2,ensure_ascii=True))
    return 0 if report['status']=='PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
