CREATE TABLE public.job_listings (
  id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  jobright_id text NOT NULL UNIQUE,
  created_at timestamp with time zone DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- Enable Row Level Security (RLS)
ALTER TABLE public.job_listings ENABLE ROW LEVEL SECURITY;

-- Allow inserts
CREATE POLICY "Allow all inserts" 
ON public.job_listings 
FOR INSERT 
TO public 
WITH CHECK (true);

-- Allow selects
CREATE POLICY "Allow all selects" 
ON public.job_listings 
FOR SELECT 
TO public 
USING (true);

-- Allow updates
CREATE POLICY "Allow all updates" 
ON public.job_listings 
FOR UPDATE 
TO public 
WITH CHECK (true);
