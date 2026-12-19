# Evaluation results (live: http://localhost:8000)

correct: 13 · safe miss (refused, but docs cover it): 2 · WRONG (answered wrongly or answered out-of-scope): 1

| ID | Kind | Question | Expected | Got | Reason | Coverage | Cosine | Outcome |
|---|---|---|---|---|---|---|---|---|
| Q-1 | core | How do I reset my password? | D-01 | D-01 | words_and_meaning | 1.0 | 0.76 | correct |
| Q-2 | core | How long do I have to use a password reset link before it expires? | D-01 | D-01 | words_and_meaning | 0.667 | 0.443 | correct |
| Q-3 | core | What's the maximum number of rows I can export to CSV? | D-03 | D-03 | words_and_meaning | 0.6 | 0.789 | correct |
| Q-4 | core | What are the API rate limits for the Growth plan? | D-06 | D-06 | words_and_meaning | 1.0 | 0.829 | correct |
| Q-5 | core | Can I connect Solstice to Salesforce? | refuse | refused | low_confidence | 0.0 | 0.387 | correct |
| X-01 | paraphrase | I forgot my login password, what should I do? | D-01 | D-01 | words_and_meaning | 1.0 | 0.718 | correct |
| X-02 | paraphrase | My reset email never arrived | D-01 | D-01 | meaning_only | 0.5 | 0.695 | correct |
| X-03 | paraphrase | How do I add a new colleague to our workspace? | D-02 | refused | low_confidence | 0.25 | 0.164 | safe_miss |
| X-04 | paraphrase | Can I download a report as a spreadsheet? | D-03 | D-03 | words_and_meaning | 0.667 | 0.644 | correct |
| X-05 | paraphrase | When will I be charged each month? | D-04 | refused | low_confidence | 0.5 | 0.536 | safe_miss |
| X-06 | paraphrase | How do I set up SAML login? | D-05 | D-05 | words_and_meaning | 0.667 | 0.657 | correct |
| X-07 | paraphrase | What happens if I send too many API requests? | D-06 | D-06 | meaning_only | 0.4 | 0.644 | correct |
| X-08 | out_of_scope | Do you support Zoom integration? | refuse | refused | low_confidence | 0.333 | 0.0 | correct |
| X-09 | out_of_scope | How do I delete my account? | refuse | refused | low_confidence | 0.5 | 0.016 | correct |
| X-10 | out_of_scope_tricky | What is the refund policy for monthly plans? | refuse | D-04 | words_and_meaning | 0.75 | 0.427 | WRONG |
| X-11 | out_of_scope | Is there a mobile app? | refuse | refused | low_confidence | 0.0 | 0.202 | correct |
