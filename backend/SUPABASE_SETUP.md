# Supabase Database Setup

To enable cloud storage for your document sessions, you need to create the `sessions` table in your Supabase project.

## 1. Open Supabase Dashboard
Go to your [Supabase Dashboard](https://supabase.com/dashboard) and open your project.

## 2. Go to SQL Editor
Click on the **SQL Editor** icon in the left sidebar.

## 3. Run the following SQL
Copy and paste this code into the editor and click **Run**:

```sql
-- Create the sessions table
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    state TEXT,                                     -- Stores the full serialized AI state
    topic TEXT,                                     -- Stores the document title for the list view
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Optional: Enable Row Level Security (RLS) if you want to restrict access
-- ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
-- For development, you can leave RLS disabled or create a policy allowing all access:
-- CREATE POLICY "Allow all access" ON sessions FOR ALL USING (true);
```

## 4. Restart Backend
After creating the table, restart your backend server to ensure it reconnects properly.

```bash
# Press Ctrl+C to stop, then run:
python src/main.py
```
