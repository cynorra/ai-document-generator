# Supabase Migration

Since your `sessions` table already exists, you just need to add the `topic` column to fix the "column does not exist" error.

## Run this SQL in Supabase SQL Editor:

```sql
ALTER TABLE sessions 
ADD COLUMN IF NOT EXISTS topic TEXT;
```

This will add the missing column without validating existing data, which is safe and instant. The application will automatically start populating it for new and updated documents.
