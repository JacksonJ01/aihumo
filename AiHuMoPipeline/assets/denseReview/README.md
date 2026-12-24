# Dense review in a source checkout

The public checkout contains the review code and ordered schema. The local
denseModel.joblib includes example-level workout measurements. Keep it private.
A trusted copy is required for trained dense inference and the model smoke test.
The application checks the pinned digest in src/aihumo/denseReview.py before
loading. Do not load an untrusted joblib or change the digest to bypass this check.

For a source-only review, run the feature, motion, rule and streaming tests.
The trained-model smoke test skips when the private file is absent. Review of
the feature mathematics does not require a trained model.

The optional full recording test uses local inputs. Set AIHUMO_LIVE_QA_VIDEO,
AIHUMO_LIVE_QA_REFERENCE and AIHUMO_LIVE_QA_OUTPUT explicitly for the matching
5,021-frame fixture. AIHUMO_LIVE_QA_PARTICIPANT and AIHUMO_LIVE_QA_VIDEO_ID
override the generic identifiers. Do not commit recordings, labels or exports.
