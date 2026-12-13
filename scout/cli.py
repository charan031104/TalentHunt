import argparse, json
from pathlib import Path
from .models import Brief
from .analysis import markdown
from .export import pdf_bytes
from .conversation import normalize_approval

def save(output, folder):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    brief=Brief.model_validate(output['brief'])
    (folder/'brief.json').write_text(brief.model_dump_json(indent=2)+'\n',encoding='utf-8')
    (folder/'brief.md').write_text(markdown(brief),encoding='utf-8')
    (folder/'questions.json').write_text(json.dumps(brief.run_notes['questions_and_answers'],ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (folder/'brief.pdf').write_bytes(pdf_bytes(brief))
    return brief

def main():
    from .runtime import Run
    parser=argparse.ArgumentParser(description='Talent Market Scout — live Adzuna research')
    parser.add_argument('request'); parser.add_argument('--provider',choices=['gemini','groq','ollama','openai']); parser.add_argument('--target',type=int,default=100); parser.add_argument('--approve-plan',action='store_true'); parser.add_argument('--out',default='outputs/latest')
    args=parser.parse_args(); run=None
    try:
        run=Run(args.target,provider=args.provider); result=run.start(args.request,args.approve_plan)
        while result.get('__interrupt__'):
            pause=result['__interrupt__'][0].value
            if pause.get('plan'): print(json.dumps(pause['plan'],indent=2))
            for q in pause['questions']: print(q)
            answer=input('Answer (or /cancel): ').strip()
            if answer=='/cancel': return 1
            if not answer or len(answer)>2000: print('Please enter 1–2,000 characters.'); continue
            if pause['kind']=='approval':
                try: answer=normalize_approval(answer)
                except ValueError as err: print(err); continue
            result=run.resume(answer)
        print(markdown(save(result,args.out))); return 0
    except (KeyboardInterrupt,EOFError): print('Run cancelled.'); return 1
    except Exception: print('Run could not complete. Check .env, dependencies, provider quotas and input. No provider details logged.'); return 1
    finally:
        if run: run.close()
if __name__=='__main__': raise SystemExit(main())
