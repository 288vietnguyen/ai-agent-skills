## QE FLOW SKILL


1. Requirement Dab information (endpoint, domain, headers, payloads, ...) Summary the context of DAB change

2. Summary, make the plan for the change, test plan. (Using Bedrock)

3. Generate TestCase 
  - Input: Summary Dab, .json format, standard policy, Plan
  - Ouput: .json file test case for the new feature

4. Execute Test case
  - Input: .json file test case
  - Use python script to read, execute this .json file

  If  Succes -> refer to step 5
      False -> Refert to Step 6

5. Summary Report, Create HTML page and response to User

6. Verify Test case False, send back the information to Step 3 
  - Input for step 3: Test case fasle, Summary Dab, .json format, standard policy