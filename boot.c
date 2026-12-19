typedef unsigned int u32;
extern int _NSGetExecutablePath(char*,u32*);
extern char* strrchr(const char*,int);
extern int snprintf(char*,unsigned long,const char*,...);
extern void* dlopen(const char*,int);
extern void* dlsym(void*,const char*);
extern char* dlerror(void);
extern int puts(const char*);
extern char *realpath(const char*,char*);
int main(void){
 char path[4096],exe[4096],home[4096],lib[4096],script[4096];
 u32 n=sizeof path;
 if(_NSGetExecutablePath(path,&n)||!realpath(path,exe))return 1;
 char *end=strrchr(path,'/');
 if(!end)return 1;
 *end=0;
 snprintf(home,sizeof home,"%s/../Resources/runtime",path);
 snprintf(lib,sizeof lib,"%s/lib/libpython3.12.dylib",home);
 snprintf(script,sizeof script,"%s/../Resources/remote.py",path);
 void* py=dlopen(lib,10);
 if(!py){puts(dlerror());return 2;}
 void (*sethome)(int*)=dlsym(py,"Py_SetPythonHome");
 int* (*decode)(const char*,void*)=dlsym(py,"Py_DecodeLocale");
 int (*run)(int,char**)=dlsym(py,"Py_BytesMain");
 if(!run||!sethome||!decode)return 3;
 int *h=decode(home,0);
 if(!h)return 4;
 sethome(h);
 char *args[]={exe,"-I","-B",script,0};
 return run(4,args);
}
