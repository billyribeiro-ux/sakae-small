"""Optional source-only warning about discarding a Tokio semaphore guard."""
from pygments.lexers import RustLexer
from pygments.token import Comment, String

WARNING=('The Ok(_) pattern discards the semaphore permit immediately. If the permit must cover '
         'asynchronous work, keep a named binding alive through the awaited operation. '
         'Check both the error path and the in-flight state.')


def inspect(source):
    """Report a narrow let-else idiom. Never execute, rewrite or approve code here."""
    if 'try_acquire' not in source:return []
    tokens=[value if kind not in String else '<literal>'
            for kind,value in RustLexer().get_tokens(source) if value.strip() and kind not in Comment]
    pattern=['let','Ok','(','_',')','=']
    for i,token in enumerate(tokens):
        if token!='let' or tokens[i:i+6]!=pattern:continue
        for j in range(i+6,min(i+100,len(tokens))):
            if tokens[j] in (';','{','}'):break
            if (tokens[j]=='.' and tokens[j+1:j+2] in (['try_acquire_owned'],['try_acquire'])
                    and tokens[j+2:j+5]==['(',')','else']):
                return [WARNING]
    return []


if __name__=='__main__':
    import sys
    for note in inspect(sys.stdin.read()):print(note)
