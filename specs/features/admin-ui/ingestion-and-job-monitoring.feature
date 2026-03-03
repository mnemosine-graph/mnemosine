@web
Feature: Ingestion and Job Monitoring
  Admin UI allows writers to ingest text files into a graph and monitor ingestion job status.

  Background:
    Given the user is authenticated with write permission on a graph
    And the user has selected that graph

  # --- Happy Path ---

  @critical
  Scenario: Navigate to ingestion tab
    When the user switches to the "Ingestion" tab
    Then a table of ingestion jobs for the selected graph is displayed
    And each job row shows its status, file name, and timestamps
    And an "Add file" button is visible above the table

  @critical
  Scenario: Submit files for ingestion
    Given the user is on the Ingestion tab
    When the user clicks "Add file"
    Then a modal dialog opens
    And the modal accepts files via drag-and-drop or file selector
    When the user drops or selects one or more .txt or .md files
    And confirms the submission
    Then one ingestion job per file is created via the API
    And the modal closes
    And the new jobs appear in the table with status "pending"

  @critical
  Scenario: Job progresses through statuses
    Given an ingestion job has been submitted
    Then the table periodically polls for job status updates
    And the job status transitions from "pending" to "running" to "completed"
    And the completed job shows entity and relation counts in the result

  # --- Actors ---

  Scenario: Reader cannot access ingestion tab
    Given the user is authenticated with read-only permission on a graph
    When the user views the graph interface
    Then the "Ingestion" tab is not available

  # --- Input Validation ---

  Scenario: Reject unsupported file types
    Given the upload modal is open
    When the user drops or selects a file with an unsupported extension (e.g. .pdf, .png, .zip)
    Then an error message is displayed in the modal
    And the file is not submitted

  Scenario: Reject empty files
    Given the upload modal is open
    When the user drops or selects an empty file (0 bytes)
    Then an error message is displayed in the modal
    And the file is not submitted

  # --- System Errors ---

  Scenario: Partial submission failure
    Given the upload modal is open
    And the user has selected 3 valid files
    When the submission is confirmed
    And the API call fails for one of the files
    Then the successfully submitted jobs appear in the table
    And an error message is shown for the file that failed

  Scenario: Polling failure
    Given the user is on the Ingestion tab with jobs displayed
    When the backend becomes unreachable during status polling
    Then an error message is displayed above the table
    And the table retains the last known job statuses

  # --- Idempotency ---

  Scenario: Duplicate file submission creates separate jobs
    Given the user has already ingested a file named "notes.txt"
    When the user submits the same file "notes.txt" again
    Then a new separate ingestion job is created
    And both jobs appear independently in the table

  # --- Concurrency ---

  Scenario: Multiple writers see all jobs
    Given two users with write permission are viewing the Ingestion tab on the same graph
    When each user submits an ingestion job
    Then both jobs are visible in the table for both users

  # --- Rollback / Retry ---

  Scenario: Retry a failed job
    Given an ingestion job has status "failed" in the table
    Then a "Retry" action is available on that job row
    When the user clicks "Retry"
    Then a new ingestion job is created with the same file content
    And the new job appears in the table with status "pending"
